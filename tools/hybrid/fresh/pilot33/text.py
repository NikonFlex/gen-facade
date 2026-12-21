"""Шаблон и пример для шага 1 пилота 3.3, gf#855."""

from collections.abc import Sequence
from pathlib import Path
from typing import cast

from genfacade import parts
from genfacade.config import Config
from genfacade.metrics import prompt
from genfacade.metrics.prompt import ClaimKind
from genfacade.models.ontology import FLOOR_RU, ROOF_RU
from genfacade.models.step1_schema import Step1Patch, Step1Response
from genfacade.schema import EPS, ElementClass, FacadeSheet, Sample, Source
from genfacade.train import step1_lora, step1_records
from genfacade.train.step1_records import CorpusRecord, LangKind, ModeKind


def _check_main(sheet: FacadeSheet) -> None:
    spec = sheet.spec
    main = parts.main_wing(sheet.wings)
    if sheet.roofs and sheet.roofs[main].kind != spec.roof.kind:
        raise ValueError("Крыша основной части не совпала с параметрами дома")
    if len(spec.floor_heights_m) != spec.floors or abs(
        spec.floor_levels()[-1] - spec.eaves_m
    ) > EPS:
        raise ValueError("Этажи синтетического дома не сходятся с карнизом")
    runs = [r for f in sheet.facades for r in f.runs]
    if runs and {r.floors for r in runs if r.part == main} != {spec.floors}:
        raise ValueError("Этажность основной части не совпала с участками стен")
    if not sheet.facades or any(not f.silhouette for f in sheet.facades):
        raise ValueError("Нет контура стены для проверки высоты")
    top = max(y for f in sheet.facades if f.silhouette for _, y in f.silhouette)
    if abs(top - spec.eaves_m) > EPS:
        raise ValueError("Карниз не совпал с высотой стен дома")


def _template(sheet: FacadeSheet, cfg: Config) -> str:
    spec = sheet.spec
    if spec.style not in cfg.styles.styles:
        raise ValueError(f"Неизвестный профиль генератора {spec.style}")
    # «Русский деревянный» разбирается как другой профиль и требование отделки деревом.
    label = ("усадебный" if spec.style == "russian_timber"
             else cfg.drawing.labels.style[spec.style])
    count = sum(e.cls is ElementClass.WINDOW for f in sheet.facades for e in f.elements)
    phrase = (
        f"{FLOOR_RU[spec.floors].capitalize()} основной объём. "
        f"{ROOF_RU[spec.roof.kind].capitalize()} основной части. "
        f"Профиль «{label}». Всего окон {count}."
    )
    evaluation = prompt.evaluate(phrase, sheet, cfg)
    actual = [(r.claim.kind, r.claim.expected) for r in evaluation.results]
    if actual != [
        (ClaimKind.FLOORS, spec.floors),
        (ClaimKind.ROOF, spec.roof.kind),
        (ClaimKind.STYLE, spec.style),
        (ClaimKind.TOTAL_WINDOWS, count),
    ]:
        raise ValueError(f"Разбор описания изменил состав или значения требований {actual}")
    if any(r.passed is not True for r in evaluation.results):
        raise ValueError("Лист не подтверждает описание")
    return phrase


def describe(sample: Sample, cfg: Config) -> tuple[str, dict[str, object]]:
    """Проверить итоговый лист и вернуть описание и запись Qwen с общим идентификатором."""
    if sample.source is not Source.SYNTHETIC:
        raise ValueError("В пилот допускаются только синтетические дома")
    sheet = sample.sheet
    _check_main(sheet)
    phrase = _template(sheet, cfg)
    spec = sheet.spec
    answer = Step1Response(
        patch=Step1Patch(floors=spec.floors, roof_kind=spec.roof.kind, style=spec.style),
        reply="Заданы этажность, крыша основной части и профиль. Число окон относится к фасадам.",
    )
    record = CorpusRecord(sample.id, ModeKind.CREATE, LangKind.RU, None, phrase, answer)
    return phrase, record.to_chat_example()


def verify(path: Path, expected: Sequence[dict[str, object]]) -> int:
    """Сверить файл после чтения обоими загрузчиками, включая границу целевого ответа."""
    rows = step1_lora.load_training_examples(path)
    if rows != list(expected):
        raise ValueError(f"JSONL шага 1 не совпал с выпуском {path}")
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError(f"Повтор идентификатора шага 1 в {path}")
    for record, row in zip(step1_records.read_jsonl(path), rows, strict=True):
        if record.to_chat_example() != row:
            raise ValueError(f"{record.id} не восстановлен загрузчиком шага 1")
        prefix, target = step1_lora.split_prompt_and_target(row)
        messages = cast(list[dict[str, str]], row["messages"])
        answer = messages[-1]["content"] + step1_lora.IM_END + "\n"
        if target != answer or prefix + target != step1_lora.build_training_text(row):
            raise ValueError(f"{record.id} нарушена граница ответа ChatML")
    return len(rows)
