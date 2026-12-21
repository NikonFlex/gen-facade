"""gf#858 · Проверенные запросы к шагу 1 по проекции архитектурной серии."""

import hashlib
import json
import re
from pathlib import Path

from genfacade.metrics import prompt
from genfacade.metrics.prompt import ClaimKind
from genfacade.models.ontology import FLOOR_RU, MATERIALS, ROOF_RU
from genfacade.models.step1_schema import MaterialPatch, Step1Patch, Step1Response
from genfacade.schema import (
    EPS,
    Description,
    OpeningKind,
    PaletteRole,
    Source,
    Split,
    TextKind,
    ZoneRole,
)
from genfacade.train import step1_records
from genfacade.train.step1_records import CorpusRecord, LangKind, ModeKind
from tools.hybrid.fresh.corpus36 import labels
from tools.hybrid.fresh.format33 import measure
from tools.hybrid.fresh.pilot33 import text
from tools.hybrid.fresh.pilot33.check import require


def _finish(sheet, house, cfg):
    entries = [m for m in sheet.spec.materials if m.id == PaletteRole.MAIN]
    require(len(entries) == 1, "text_main_count")
    material = entries[0]
    kind = house["c"]["material"]
    # Сопоставление студии с библиотекой шага 4 не даёт точного имени для шага 1.
    projected = labels._MODELS.get(kind, kind)
    require(material.kind == projected, "text_material")
    require(material.color == house["colors"]["main"] and bool(material.color), "text_color")
    if house["metrics"]["finishes"]["exposedMain"] <= EPS:
        return None
    require(
        any(
            z.material == material.id and z.role is ZoneRole.MAIN
            for f in sheet.facades
            for z in f.zones
        ),
        "text_main_zone",
    )
    known = kind in MATERIALS and kind in cfg.library.kinds and kind in cfg.drawing.labels.kind
    return MaterialPatch(kind=kind if known else None, color=material.color)


def _request(reference, patch, count, cfg):
    key, projected = reference
    code = hashlib.sha256(key.encode()).digest()
    adjective = FLOOR_RU[patch.floors]
    floor = "один этаж" if patch.floors == 1 else "два этажа"
    opening = (
        f"Хочу {adjective} дом",
        f"Нужен дом в {floor}",
        f"Спроектируй {adjective} коттедж",
        f"Сделай дом в {floor}",
        f"{adjective.capitalize()} дом",
    )
    roof = ROOF_RU[patch.roof_kind]
    cover = (
        roof.capitalize(),
        f"Нужна {roof}",
        f"Пусть будет {roof}",
        f"Подойдёт {roof}",
    )
    name = f"В параметрах дома — {roof}" if projected else cover[code[1] % len(cover)]
    parts = [name, f"Всего окон {count}"]
    if m := patch.materials.get(PaletteRole.MAIN):
        detail = f"Основной цвет стен {m.color}"
        if m.kind:
            parts.append(f"Базовая отделка стен — {cfg.drawing.labels.kind[m.kind]}")
        parts.append(detail)
    if code[2] % 2:
        parts.append(parts.pop(0))
    return ". ".join([opening[code[0] % len(opening)], *parts]) + "."


def _literal(phrase, patch, cfg):
    # Парсер описаний умеет группы материалов и словесные цвета, но не точные HEX.
    mat = patch.materials.get(PaletteRole.MAIN)
    colors = re.findall(r"Основной цвет стен (#[0-9a-fA-F]{6})\.", phrase)
    materials = re.findall(r"Базовая отделка стен — ([^.]+)\.", phrase)
    require(colors == ([mat.color] if mat else []), "text_hex")
    expected = [cfg.drawing.labels.kind[mat.kind]] if mat and mat.kind else []
    require(materials == expected, "text_label")


def _evaluate(phrase, sample, count, cfg):
    sheet = sample.sheet
    evaluation = prompt.evaluate(phrase, sheet, cfg)
    found, missed = {}, []
    for r in evaluation.results:
        if r.claim.kind is ClaimKind.UNVERIFIABLE:
            require(
                r.claim.clause.startswith(("Основной цвет стен ", "Базовая отделка стен ")),
                "text_unknown",
            )
            missed.append(r.claim.clause)
            continue
        require(r.passed is True and r.claim.kind not in found, "text_unconfirmed")
        found[r.claim.kind] = r.claim.expected
    materials = found.pop(ClaimKind.MATERIAL, ())
    require(
        found
        == {
            ClaimKind.FLOORS: sheet.spec.floors,
            ClaimKind.ROOF: sheet.spec.roof.kind,
            ClaimKind.TOTAL_WINDOWS: count,
        },
        "text_parser",
    )
    return {
        "parser_checked": len(found) + bool(materials),
        "parser_unverified": len(missed),
        "parser_missing": missed,
        "parser_group": len(materials) > 1,
    }


def _target(sample, house, cfg):
    require(sample.source is Source.SYNTHETIC, "text_source")
    spec = sample.sheet.spec
    require(spec.floors in (1, 2) and spec.floors == house["c"]["floors"], "text_floors")
    require(spec.roof.kind == house["c"]["roof"], "text_roof")
    count = sum(o["kind"] == OpeningKind.WINDOW for w in house["walls"] for o in w["openings"])
    main = _finish(sample.sheet, house, cfg)
    patch = Step1Patch(
        floors=spec.floors,
        roof_kind=spec.roof.kind,
        materials={PaletteRole.MAIN: main} if main else {},
    )
    return patch, main, count


def make(sample, house, cfg):
    """Связать один запрос, исходный проект, Sample и ответ Qwen."""
    patch, main, count = _target(sample, house, cfg)
    phrase = _request((sample.id, house["c"].get("gableForm")), patch, count, cfg)
    _literal(phrase, patch, cfg)
    stats = _evaluate(phrase, sample, count, cfg)
    claims = 3 + bool(main) + bool(main and main.kind)
    require(stats["parser_checked"] + stats["parser_unverified"] == claims, "text_claims")
    reply = f"Заданы этажность и тип крыши. Число окон в раскладке — {count}."
    response = Step1Response(patch=patch, reply=reply)
    record = CorpusRecord(sample.id, ModeKind.CREATE, LangKind.RU, None, phrase, response)
    descriptions = [Description(kind=TextKind.TEMPLATE, text=phrase)]
    require(not sample.texts or sample.texts == descriptions, "text_source_conflict")
    sample.texts = descriptions
    stats.update(
        request=phrase,
        patch=patch.model_dump(mode="json", exclude_defaults=True),
        claims=claims,
        main=main.kind if main else None,
        color=main.color if main else None,
        windows=count,
    )
    return record.to_chat_example(), stats


def _example(root, row):
    request = row["messages"][1]["content"]
    answer = json.loads(row["messages"][2]["content"])
    full = measure.representations("R1", answer)
    patch = measure.representations("P1", measure.patch(answer))
    for name, content in {
        "request.txt": request,
        "answer.yaml": full["yaml"],
        "patch.p1": patch["compact"],
        "patch.yaml": patch["yaml"],
    }.items():
        (root / name).write_text(content, encoding="utf-8")


def write(root: Path, rows: dict[str, list[dict]]) -> dict:
    """Сохранить обе части с повторным чтением и показать пример без смены формата обучения."""
    require(set(rows) == {Split.TRAIN, Split.VAL} and all(rows.values()), "step1_split")
    ids = [row["id"] for group in rows.values() for row in group]
    require(len(ids) == len(set(ids)), "step1_duplicate")
    root.mkdir(exist_ok=True, parents=True)
    stats, prompts = {}, {}
    for part in (Split.TRAIN, Split.VAL):
        path = root / f"{part}.jsonl"
        path.write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows[part]), encoding="utf-8"
        )
        stats[part] = text.verify(path, rows[part])
        prompts[part] = [
            step1_records.normalize_prompt(r["messages"][1]["content"]) for r in rows[part]
        ]
    train = set(prompts["train"])
    example = rows["train"][0]
    _example(root, example)
    return {
        **stats,
        "distinct_text": len(train.union(prompts["val"])),
        "val_text_seen": sum(t in train for t in prompts["val"]),
        "example_id": example["id"],
    }
