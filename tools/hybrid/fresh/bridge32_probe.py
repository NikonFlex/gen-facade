"""Probe the isolated nominal projection of the gf#854 studio bundles."""

import json
import math
import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from genfacade import config, pipeline, snap, unfold, validate
from genfacade.datasets import genplan_writer, store
from genfacade.plan.genplan_svg import PlanError
from genfacade.plan.preprocess import preprocess
from genfacade.schema import (
    OPENINGS,
    BuildingType,
    Description,
    Element,
    ElementClass,
    FixedField,
    HouseSpec,
    Material,
    MaterialZone,
    Mode,
    OpeningKind,
    PaletteRole,
    Roof,
    RoofKind,
    Sample,
    Side,
    Source,
    Split,
    TextKind,
    ZoneRole,
)
from genfacade.train import constraints, corpus, fit, tokens
from tools.hybrid.fresh import bridge32, bundle32, bundle32_sides

IDS = ("kit-lev3-base", "kit-lev3-variant", "lev2-skr-base", "lev2-skr-variant")


def read(folder):
    expected = json.loads((folder / "checks.json").read_bytes())["sha256"]
    if {p.name for p in folder.iterdir()} != set(expected) | {"checks.json"}:
        raise ValueError("Изменён состав комплекта")
    for name, digest in expected.items():
        path = folder / name
        if bundle32.digest(path.read_bytes()) != digest:
            raise ValueError(f"{path} · изменён файл")
    house = json.loads((folder / "house.json").read_bytes())
    levels = json.loads((folder / "sides.json").read_bytes())
    if levels != bundle32_sides.annotations(house):
        raise ValueError("Разметка сторон не соответствует дому")
    return house, levels, expected["house.json"]


def _spec(house):
    c = house["c"]
    (plane,) = house["planes"]
    if c["floors"] != 1 or c["grade"] or c["roof"] != RoofKind.SHED:
        raise ValueError("Ожидается одноэтажный дом с односкатной крышей и ровным участком")
    pitch = math.degrees(math.atan(math.hypot(*plane[:2])))
    main = Material(id=PaletteRole.MAIN, kind=c["material"], color=house["colors"]["main"])
    return HouseSpec(
        building_type=BuildingType.COTTAGE,
        floors=1,
        floor_heights_m=[c["level"]],
        plinth_m=c["base"],
        eaves_m=c["base"] + c["level"],
        roof=Roof(kind=RoofKind.SHED, pitch_deg=pitch),
        materials=[main],
    )


def _element(index, obj, plinth):
    kind = bundle32_sides.KINDS[obj["kind"]]
    cls = ElementClass.WINDOW if kind is OpeningKind.WINDOW else ElementClass.DOOR
    return Element(
        id=f"o{index}",
        cls=cls,
        floor=1,
        x_m=obj["u"] - obj["width"] / 2,
        y_m=plinth + obj["b"],
        w_m=obj["width"],
        h_m=obj["t"] - obj["b"],
        fixed=[FixedField.X, FixedField.W],
    )


def nominal(house, level, floor, folder):
    sheet = pipeline.walls(_spec(house), floor)
    for facade, index in zip(sheet.facades, level["walls"], strict=True):
        wall = house["walls"][index]
        facade.elements = [
            _element(i, obj, sheet.spec.plinth_m) for i, obj in enumerate(wall["openings"])
        ]
    text = Description(kind=TextKind.TEMPLATE, text=(folder / "description.txt").read_text())
    return Sample(
        id=folder.name,
        source=Source.SYNTHETIC,
        split=Split.VAL,
        plan=floor,
        sheet=sheet,
        texts=[text],
    )


def _zone_pair(spec, length):
    rect = MaterialZone.rect
    return [
        rect(ZoneRole.PLINTH, PaletteRole.PLINTH, (0, 0, length, spec.plinth_m)),
        rect(ZoneRole.MAIN, PaletteRole.MAIN, (0, spec.plinth_m, length, spec.eaves_m)),
    ]


def _cut(element, points, base):
    xs = [element.x_m, element.x_m + element.w_m]
    ys = [min(y for _, y in points), max(y for _, y in points)]
    corners = [(a, b) for a in xs for b in ys]
    if len(points) != 4 or any(min(math.dist(p, c) for p in points) > 1e-8 for c in corners):
        raise ValueError("Ожидается прямоугольный вырез во всю ширину проёма")
    element.y_m = base + ys[0]
    element.h_m = ys[1] - ys[0]


def projection(sample, house, level):
    if house["metrics"]["finishes"]["zones"]:
        raise ValueError("Зональная отделка вне пробы")
    rendered = sample.model_copy(deep=True)
    spec = rendered.sheet.spec
    spec.materials.append(
        Material(
            id=PaletteRole.PLINTH, kind=spec.materials[0].kind, color=house["colors"]["plinth"]
        )
    )
    for wall in rendered.sheet.facades:
        wall.zones = _zone_pair(spec, wall.side.length_m)
    for part in house.get("decor", {}).get("parts", []):
        if "cut" in part:
            wall = rendered.sheet.facades[level["walls"].index(part["wall"])]
            _cut(wall.elements[part["opening"]], part["cut"], spec.plinth_m)
    return Sample.model_validate(rendered.model_dump())


def issues(sheet, cfg):
    found = validate.validate(sheet, cfg.checks)
    return dict(Counter(v.rule for v in found))


def _guard(ids, words, context, cfg):
    bare, mode = context
    guard = constraints.guard(bare, mode, constraints.Vocab(words), cfg)
    if guard is None:
        raise ValueError("Нет стража")
    for pos, t in enumerate(ids[1:], start=1):
        if t in guard.banned():
            return {"index": pos, "token": words[t]}
        guard.step(t)
    return None


def _boxes(wall):
    return sorted((e.cls, e.x_m, e.w_m, e.y_m, e.h_m) for e in wall.elements if e.cls in OPENINGS)


def _deviation(sheet, snapped):
    horizontal, vertical = [], []
    for a, b in zip(sheet.facades, snapped.facades, strict=True):
        for old, new in zip(_boxes(a), _boxes(b), strict=True):
            if old[0] != new[0]:
                raise ValueError("Меняется тип проёма")
            horizontal.extend([abs(old[1] - new[1]), abs(old[2] - new[2])])
            vertical.extend([abs(old[3] - new[3]), abs(old[4] - new[4])])
    return {"x_or_width_m": max(horizontal), "y_or_height_m": max(vertical)}


def roundtrip(sheet, rows, words, cfg):
    summary = {}
    for seq, at, mode in zip(rows.ids, rows.answer_at, rows.mode, strict=True):
        if [words[t] for t in seq] != tokens.encode(sheet, mode, cfg):
            raise ValueError("Загрузчик вернул другую запись")
        bare = tokens.given_sides(tokens.bare(sheet), mode)
        decoded = tokens.decode([words[t] for t in seq[at:]], bare, cfg)
        snapped = snap.snap(decoded, cfg.checks)
        summary[mode] = {
            "length": len(seq),
            "given": sum(len(f.side.openings) for f in bare.facades),
            "decoded": sum(len(f.elements) for f in decoded.facades),
            "validation": issues(decoded, cfg),
            "after_snap": issues(snapped, cfg),
            "max_delta": _deviation(sheet, snapped),
            "guard": _guard(seq[at:], words, (bare, mode), cfg),
        }
    if set(summary) != set(Mode) or len(rows.ids) != len(Mode):
        raise ValueError("Ожидается по одной записи на режим")
    return summary


def load_sample(sample, cfg, root):
    paths = cfg.data.paths.model_copy(update={"samples_dir": root})
    isolated = cfg.model_copy(update={"data": cfg.data.model_copy(update={"paths": paths})})
    store.write(sample, root)
    if store.read(root, sample.source, sample.id) != sample:
        raise ValueError("Sample изменился при чтении")
    corpus.build(sample.source, isolated)
    return fit.load(sample.source, isolated)


def probe(sample, cfg):
    with TemporaryDirectory() as name:
        loaded = load_sample(sample, cfg, Path(name))
        return roundtrip(sample.sheet, loaded.parts[sample.split], loaded.words, cfg)


def _counts(plan):
    return {
        "walls": len(plan.walls),
        "openings": len(plan.openings),
        "sealed": sum(o.sealed for o in plan.openings),
        "visible": sum(len(s.openings) for s in plan.sides),
        "entrance_side": plan.sides[0].orientation,
        "length": plan.sides[0].length_m,
    }


def _svg(content, cfg, mode):
    try:
        return _counts(preprocess(content, mode, cfg.plan))
    except PlanError as exc:
        return {"error": str(exc)}


def project(folder, cfg, seen):
    h, levels, key = read(folder)
    report = {"original": {m: _svg(folder / "plan.svg", cfg, m) for m in Mode}}
    if key in seen:
        return report | {"duplicate": seen[key]}
    seen[key] = folder.name
    sides = [Side.model_validate(s) for s in levels[0]["sides"]]
    try:
        unfold.plan_corners(sides)
    except PlanError as exc:
        return report | {"unsupported": str(exc)}
    draft = bridge32.draft(sides, h["r"]["thickness"])
    svg = genplan_writer.svg(draft, cfg.synthetic.canvas)
    report["writer"] = {m: _svg(svg, cfg, m) for m in Mode}
    plans = {m: bridge32.metric_plan(draft, sides, m) for m in Mode}
    report["metric"] = {m: _counts(p) for m, p in plans.items()}
    plan = plans[Mode.WITH_OPENINGS]
    bridge32.compare(sides, plan.sides)
    sample = nominal(h, levels[0], plan, folder)
    report["cuts"] = sum("cut" in p for p in h["decor"]["parts"])
    report["validation"] = issues(sample.sheet, cfg)
    report["loaded"] = probe(sample, cfg)
    rendered = projection(sample, h, levels[0])
    report["projected"] = {
        "validation": issues(rendered.sheet, cfg),
        "loaded": probe(rendered, cfg),
    }
    return report


def run(site):
    seen = {}
    cfg = config.load()
    return {key: project(site / key, cfg, seen) for key in IDS}


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), indent=2, ensure_ascii=False))
