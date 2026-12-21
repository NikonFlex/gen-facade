"""Шаг 1 для одной проверенной проекции проекта a1-1, gf#855."""

import math
from pathlib import Path

from genfacade.config import Config
from genfacade.metrics import prompt
from genfacade.metrics.prompt import ClaimKind
from genfacade.models.step1_schema import MaterialPatch, Step1Patch, Step1Response
from genfacade.schema import (
    EPS,
    FacadeSheet,
    OpeningKind,
    PaletteRole,
    Sample,
    Source,
    Split,
    ZoneRole,
)
from genfacade.train import step1_records
from genfacade.train.step1_records import CorpusRecord, LangKind, ModeKind
from tools.hybrid.fresh.format33 import measure
from tools.hybrid.fresh.pilot33 import text

REQUEST = "Одноэтажный дом. Односкатная крыша. Стены покрыты штукатуркой. Всего окон 9."


def _finish(sheet: FacadeSheet, house: dict) -> str:
    finish = house["metrics"]["finishes"]
    if (finish["zones"] or finish["exposedMain"] <= EPS
            or abs(finish["exposedMain"] - finish["exposed"]) > EPS):
        raise ValueError("Шаблон требует единственной открытой отделки стен")
    main = [m for m in sheet.spec.materials if m.id == PaletteRole.MAIN]
    if len(main) != 1 or main[0].kind != house["c"]["material"]:
        raise ValueError("Материал стен не совпал с проектом")
    if not main[0].color or main[0].color != house["colors"]["main"]:
        raise ValueError("Цвет стен не совпал с проектом")
    for wall in sheet.facades:
        roles = {zone.material for zone in wall.zones if zone.role is ZoneRole.MAIN}
        if roles != {main[0].id}:
            raise ValueError("Отсутствует основная отделка на стене")
    return main[0].kind


def _check(sheet: FacadeSheet, house: dict, cfg: Config) -> tuple[Step1Patch, int]:
    spec = sheet.spec
    if spec.floors != house["c"]["floors"] or spec.roof.kind != house["c"]["roof"]:
        raise ValueError("Этажность или крыша не совпали с проектом")
    (plane,) = house["planes"]
    slope = math.hypot(*plane[:2])
    if slope <= EPS or abs(math.degrees(math.atan(slope)) - spec.roof.pitch_deg) > EPS:
        raise ValueError("Уклон не совпал с плоскостью односкатной крыши")
    material = _finish(sheet, house)
    count = sum(o["kind"] == OpeningKind.WINDOW for w in house["walls"] for o in w["openings"])
    expected = [
        (ClaimKind.FLOORS, spec.floors),
        (ClaimKind.ROOF, spec.roof.kind),
        (ClaimKind.MATERIAL, frozenset({material})),
        (ClaimKind.TOTAL_WINDOWS, count),
    ]
    checked = prompt.evaluate(REQUEST, sheet, cfg)
    if [(r.claim.kind, r.claim.expected) for r in checked.results] != expected:
        raise ValueError("Набор требований не совпал с домом студии")
    if any(r.passed is not True for r in checked.results):
        raise ValueError("Лист не подтверждает требования описания")
    patch = Step1Patch(floors=spec.floors, roof_kind=spec.roof.kind,
                       materials={PaletteRole.MAIN: MaterialPatch(kind=material)})
    return patch, len(checked.results)


def export(sample: Sample, house: dict, root: Path, cfg: Config) -> dict:
    """Сохранить один проверочный запрос и три обратимых записи одного ответа."""
    if sample.source is not Source.SYNTHETIC or sample.split is not Split.VAL:
        raise ValueError("Для проекта студии разрешена только синтетическая проверка val")
    if sample.texts and [item.text for item in sample.texts] != [REQUEST]:
        raise ValueError("Описание в примере не совпало с запросом шага 1")
    patch, claims = _check(sample.sheet, house, cfg)
    answer = Step1Response(
        patch=patch,
        reply="Заданы один этаж, односкатная крыша и штукатурка. Число окон относится к раскладке.",
    )
    record = CorpusRecord(sample.id, ModeKind.CREATE, LangKind.RU, None, REQUEST, answer)
    data = answer.model_dump(mode="json", exclude_none=True)
    views = measure.representations("R1", data)
    root.mkdir(exist_ok=True, parents=True)
    path = root / "val.jsonl"
    step1_records.write_jsonl([record], path)
    text.verify(path, [record.to_chat_example()])
    (root / "answer.yaml").write_text(views["yaml"], encoding="utf-8")
    (root / "answer.txt").write_text(views["compact"] + "\n", encoding="utf-8")
    (root / "request.txt").write_text(REQUEST + "\n", encoding="utf-8")
    return {"request": REQUEST, "patch": measure.patch(data), "claims": claims}
