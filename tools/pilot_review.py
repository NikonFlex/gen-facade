"""Сверка пилота gf#679 по карточкам строим.дом.рф, исходной разметке и листам."""

import argparse
import json
import tomllib
from enum import StrEnum
from pathlib import Path

import shapely
from defusedxml import ElementTree

from genfacade import config, validate
from genfacade.datasets import manual
from genfacade.metrics import prompt
from genfacade.render.svg import sheet_svg
from genfacade.schema import EPS, OPENINGS, PaletteRole, Sample, Split, TextKind
from tools import corpus_audit, pilot_edits, pilot_tasks, style_probe


class Delta(StrEnum):
    LOST = "lost"
    RESIZED = "resized"
    MOVED = "moved"
    SAME = "same"


def _delta(raw, final) -> Delta:
    if final is None or raw.cls is not final.cls:
        return Delta.LOST
    if abs(raw.w_m - final.w_m) > EPS or abs(raw.h_m - final.h_m) > EPS:
        return Delta.RESIZED
    if abs(raw.x_m - final.x_m) > EPS or abs(raw.y_m - final.y_m) > EPS:
        return Delta.MOVED
    return Delta.SAME


def _openings(marks, sheet):
    for i, side in enumerate(marks.sides):
        elements = {e.id: e for e in sheet.facades[i].elements}
        raw = manual._side_elements(side, marks, sheet.spec, set())
        for mark, obj in zip(side.elements, raw, strict=True):
            if obj.cls in OPENINGS:
                final = elements.get(obj.id)
                yield dict(page=side.page, side=i, box=mark.box, element=obj.id, kind=obj.cls,
                           change=_delta(obj, final), original_m=[obj.w_m, obj.h_m],
                           sheet_m=None if final is None else [final.w_m, final.h_m])


def _lost_zones(marks, sheet):
    for i, side in enumerate(marks.sides):
        for zone in side.zones:
            raw = shapely.box(*manual._metres(zone.box, side, marks, sheet.spec))
            areas = (raw.intersection(shapely.Polygon(z.shape)).area
                     for z in sheet.facades[i].zones if z.role is zone.role)
            if not any(a > EPS * EPS for a in areas):
                yield dict(page=side.page, side=i, box=zone.box, role=zone.role)


def _pair(code, catalog, sheet):
    known = catalog is not None and sheet is not None
    return dict(code=code, catalog=catalog, sheet=sheet, match=catalog == sheet if known else None)


def _fields(real, spec):
    materials = {m.id: m.kind for m in spec.materials}
    wall = materials.get(PaletteRole.MAIN)
    roof, facade, cover = (real[k] for k in ("roofType", "facadeMaterial", "roofMaterial"))
    floors = real["aerialPartFloors"]
    return {
        "floors": _pair(floors, floors, spec.floors),
        "roof": _pair(roof, style_probe.ROOF_TYPE_MAP.get(roof), spec.roof.kind),
        "wall": _pair(facade, style_probe.FACADE_MAP.get(facade),
                      style_probe.KIND_FAMILY.get(wall, wall)),
        "cover": _pair(cover, style_probe.ROOF_MAT_MAP.get(cover), materials.get(PaletteRole.ROOF)),
    }


def review(sample: Sample, marks: manual.Markup, card: dict) -> dict:
    payload = card["payload"]
    if marks.id != sample.id or f"st-{payload['id']}" != sample.id or sample.split is Split.TEST:
        raise ValueError(f"{sample.id}: чужая карточка, разметка или тест")
    real = payload["realization"]
    code = real["architecturalStyle"]
    style = style_probe.STYLE_MAP.get(code)
    return {
        "id": sample.id, "split": sample.split,
        "style": {"source": "stroim.architecturalStyle", "code": code,
                  "value": style, "confidence": "low" if style is not None else None},
        "sources": {"catalog": f"data/stroim/cards/{payload['id']}.json#payload.realization",
                    "markup": f"markup/stroim/{sample.id}.toml",
                    "sheet": f"manual/{sample.id}.json#sheet.spec"},
        "limitations": {"cut": marks.cut, "roof_gaps": marks.roof_gaps},
        "fields": _fields(real, sample.sheet.spec),
        "openings": list(_openings(marks, sample.sheet)),
        "lost_zones": list(_lost_zones(marks, sample.sheet)),
    }


def _geometry(sheet, rendered, cfg):
    issues = validate.validate(sheet, cfg.checks)
    issues.extend(validate.validate_svg(rendered, sheet, cfg.checks))
    # Один и тот же дефект на листе и в SVG показываем один раз.
    return list({v.model_dump_json(): v.model_dump(mode="json")
                 for v in validate.errors(issues)}.values())


def _phrase(sample, text, base_id, cfg):
    result = prompt.evaluate(text, sample.sheet, cfg)
    verified = sorted({r.claim.kind for r in result.results if r.passed})
    if result.score != 1 or verified != [prompt.ClaimKind.FLOORS, prompt.ClaimKind.ROOF]:
        raise ValueError(f"{sample.id}: проверьте этажность и крышу перефразы")
    return {"id": f"{sample.id}__paraphrase", "text": text, "verified": verified,
            "base_task_id": base_id, "origin": TextKind.PARAPHRASE}


def _mullions(svg: str) -> list[dict]:
    return [line.attrib for line in ElementTree.fromstring(svg).iter()
            if line.get("class") == "mullion"]


def _row(sample, cards, cfg):
    rules = cfg.data.manual
    path = rules.paths.markup_dir / "stroim" / f"{sample.id}.toml"
    marks = manual.read(path)
    rebuilt, _ = manual.house(marks, rules)
    if rebuilt.sheet != sample.sheet or rebuilt.plan != sample.plan:
        raise ValueError(f"{sample.id}: план или лист отличается от сборки разметки")
    card = cards / f"{sample.id.removeprefix('st-')}.json"
    row = review(sample, marks, json.loads(card.read_bytes()))
    row["edits"] = pilot_edits.operations(sample, cfg)
    original = sheet_svg(sample.sheet, cfg)
    row["geometry_errors"] = _geometry(sample.sheet, original, cfg)
    changed = any(o["change"] != Delta.SAME for o in row["openings"])
    clean = not (changed or row["lost_zones"] or row["geometry_errors"])
    agreed = all(f["match"] is True for f in row["fields"].values())
    row["quality"] = {"geometry": "pass" if clean else "review",
                      "catalog": "agree" if agreed else "review"}
    for change in row["edits"]:
        change["id"] = f"{sample.id}__reference_{change['kind']}"
        updated = pilot_edits.apply(sample.sheet, change)
        svg = sheet_svg(updated, cfg)
        if change["kind"] == pilot_edits.Change.WINDOW and _mullions(svg) == _mullions(original):
            raise ValueError(f"{change['id']}: рисунок переплёта не изменился")
        if svg == original or _geometry(updated, svg, cfg) != row["geometry_errors"]:
            raise ValueError(f"{change['id']}: проверьте изменения и ошибки листа")
    return row


def build(samples: list[Sample], cards: Path, cfg: config.Config) -> list[dict]:
    pilot = pilot_tasks.generate(samples)
    pilot_tasks.validate_pilot(pilot, samples)
    phrases = tomllib.loads(Path(__file__).with_name("pilot_phrases.toml").read_text())
    houses = {s.id: s for s in samples}
    by_house: dict[str, dict] = {}
    for task in pilot:
        by_house.setdefault(task["house_id"], {})[task["kind"]] = task
    if by_house.keys() != phrases.keys():
        raise ValueError("изменился состав пилота, нужна сверка перефраз")
    rows = []
    for name, tasks in by_house.items():
        row = _row(houses[name], cards, cfg)
        base_id = tasks[pilot_tasks.TaskKind.FREE]["id"]
        row["paraphrase"] = _phrase(houses[name], phrases[name], base_id, cfg)
        rows.append(row)
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", type=Path)
    parser.add_argument("cards", type=Path)
    args = parser.parse_args()
    report, samples = corpus_audit._scan(args.corpus, keep_pilot=True)
    if error := corpus_audit._pilot_leak_error(report):
        raise ValueError(error)
    result = build(samples, args.cards, config.load())
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
