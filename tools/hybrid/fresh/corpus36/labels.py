"""gf#858 · Проекция пересобранной сцены в эталон шага 4 и проверка двух масок."""

import math

import shapely

from genfacade import pipeline, roof, snap
from genfacade.schema import (
    EPS,
    OPENINGS,
    BuildingType,
    ElementClass,
    Facing,
    HouseSpec,
    Material,
    MaterialZone,
    Mode,
    PaletteRole,
    Roof,
    RoofKind,
    Sample,
    Side,
    Source,
    Split,
    ZoneRole,
)
from genfacade.train import tokens
from tools.hybrid.fresh import bridge32_probe, bundle32_sides, transfer32
from tools.hybrid.fresh.pilot33 import check
from tools.hybrid.fresh.pilot33.check import Reject, require

# Имена model из lib.materials студии 3.1 для видов, которых нет в библиотеке Python.
_MODELS = {"slats": "wood", "panel_grid": "concrete", "cassette": "metal"}


def _spec(house, zones, cfg):
    c = house["c"]
    require(c["floors"] in (1, 2) and not c["grade"], "levels")
    require(abs(c["floors"] * c["level"] - house["eaves"]) <= EPS, "eaves")
    palette = {"main": c["material"], "plinth": c["material"]}
    for zone in zones:
        require(
            zone["role"] == ZoneRole.ACCENT
            and zone["material"] == palette.setdefault("accent", zone["material"]),
            "accent_material",
        )
        require(zone["color"] == house["colors"]["accent"], "accent_color")
    materials = []
    for key, name in palette.items():
        kind = _MODELS.get(name, name)
        require(kind in cfg.library.kinds, "material")
        materials.append(Material(id=key, kind=kind, color=house["colors"][key]))
    spec = HouseSpec(
        building_type=BuildingType.COTTAGE,
        floors=c["floors"],
        floor_heights_m=[c["level"]] * c["floors"],
        plinth_m=c["base"],
        eaves_m=house["eaves"] + c["base"],
        materials=materials,
        roof=_roof(house),
        door_color=house["colors"].get("door"),
    )
    return spec, palette


def _roof(house):
    c = house["c"]
    kind = RoofKind(c["roof"])
    pitch = math.degrees(math.atan(math.hypot(*house["planes"][0][:2])))
    down = {RoofKind.GABLE: Facing.X_MINUS, RoofKind.SHED: Facing.Y_MINUS}
    return Roof(
        kind=kind,
        pitch_deg=pitch,
        down_to=down.get(kind),
        unified=kind == RoofKind.SHED and len(house["walls"]) > 4,
    )


def _trim(zone, side, spec, cfg):
    # The wall model ends at the eaves. Keep only the rectangle below the gable.
    poly = shapely.Polygon(zone["points"])
    limit = spec.eaves_m - spec.plinth_m
    require(poly.is_valid and poly.area > EPS, "accent_shape")
    require(
        poly.bounds[0] >= -EPS and poly.bounds[1] >= -EPS and poly.bounds[2] <= side.length_m + EPS,
        "accent_outside",
    )
    below = poly.intersection(shapely.box(0, 0, side.length_m, limit))
    require(below.area > EPS and below.envelope.area - below.area <= EPS, "accent_shape")
    left, bottom, right, top = below.bounds

    def edge(x):
        if abs(x - side.length_m) <= EPS:
            return side.length_m
        return tokens.metres(tokens.units(x, cfg.tokens), cfg.tokens)

    x0, x1 = edge(left), edge(right)
    require(0 <= x0 < x1 <= side.length_m + EPS, "accent_bounds")
    rect = MaterialZone.rect(
        ZoneRole.ACCENT, PaletteRole.ACCENT, (x0, bottom + spec.plinth_m, x1, top + spec.plinth_m)
    )
    return rect, max(abs(x0 - left), abs(x1 - right)), poly.area - below.area


def _elements(house, index, spec):
    openings = house["walls"][index]["openings"]
    records = house["metrics"]["details"][index]["items"]
    require(len(records) == len(openings), "detail_count")
    for i, (o, record) in enumerate(zip(openings, records, strict=True)):
        el = bridge32_probe._element(i, o, spec.plinth_m)
        el.floor = 1 + math.floor(o["b"] / house["c"]["level"])
        require(el.floor <= spec.floors, "floor")
        if el.floor > 1:
            el.fixed = []
        if el.cls == ElementClass.WINDOW:
            el.variant = transfer32.frame(record["cells"])
            require(el.variant.cols == o["panes"], "frame")
        yield el


def _wall_order(house, parsed):
    if (fixed := house["c"].get("fixed")) is not None:
        require(fixed == [w["openings"] for w in house["walls"]], "studio_fixed")
    require(not any("cut" in x for x in house.get("decor", {}).get("parts", [])), "cut")
    levels = bundle32_sides.annotations(house)
    walls = levels[0]["walls"]
    require(all(v["walls"] == walls for v in levels), "wall_map")
    require(len(set(walls)) == len(house["walls"]) == len(walls), "wall_count")
    sides = [Side.model_validate(s) for s in levels[0]["sides"]]
    require(set(parsed) == set(Mode), "modes")
    require(len(levels) == house["c"]["floors"], "storey_count")
    for mode in Mode:
        require(not transfer32.condition_error(sides, parsed[mode].sides, mode), "plan_sides")
    return walls


def _project(house, parsed, cfg):
    walls = _wall_order(house, parsed)
    plan = parsed[Mode.WITH_OPENINGS].model_copy(update={"source": Source.SYNTHETIC})
    zones = house["metrics"]["finishes"]["zones"]
    spec, palette = _spec(house, zones, cfg)
    sheet = pipeline.walls(spec, plan)
    for f, index in zip(sheet.facades, walls, strict=True):
        f.elements = list(_elements(house, index, spec))
        f.zones = bridge32_probe._zone_pair(spec, f.side.length_m)
    delta = omitted = 0.0
    for z in zones:
        f = sheet.facades[walls.index(z["wall"])]
        trim, error, extra = _trim(z, f.side, spec, cfg)
        omitted += extra
        f.zones.append(trim)
        delta = max(delta, error)
    require(delta <= cfg.tokens.grid_m / 2 + EPS, "accent_round")
    return (
        sheet,
        plan,
        {
            "accent_m": delta,
            "accent_above_m2": max(0.0, omitted),
            "palette": palette,
            "assumed": {"plinth": spec.materials[1].kind},
        },
    )


def _read(sample, plan, mode, cfg):
    result = check.readback(sample, plan, mode, cfg)
    require(result["opening_m"] <= EPS, "opening_changed")
    require(result["zone_m"] <= EPS, "zone_changed")
    words = tokens.encode(sample.sheet, mode, cfg)
    bare = pipeline.walls(sample.sheet.spec, plan)
    answer = words[words.index(tokens.Mark.ANSWER) :]
    decoded = tokens.decode(answer, bare, cfg)
    whole = snap.snap(decoded, cfg.checks)
    derived = [e.cls for w in whole.facades for e in w.elements if e.cls not in OPENINGS]
    return result | dict(
        tokens=len(words), given=sum(len(s.openings) for s in plan.sides), derived=derived
    )


def _height(paths, x, eaves):
    values = [eaves]
    for path in paths:
        for (u, y), (v, z) in zip(path, path[1:], strict=False):
            if min(u, v) - EPS <= x <= max(u, v) + EPS and abs(u - v) > EPS:
                values.append(y + (z - y) * (x - u) / (v - u))
    return max(values)


def _roof_error(house, sheet):
    model = roof.roofs(sheet)
    delta = 0.0
    for i, w in enumerate(house["walls"]):
        above = roof.house_above(model, (-i) % len(sheet.facades)) if model else []
        paths = [p + [p[0]] for p in above]
        xs = {x for ring in [w["top"], *paths] for x, _ in ring}
        for x in xs:
            actual = _height([w["top"]], x, house["eaves"]) + sheet.spec.plinth_m
            delta = max(delta, abs(actual - _height(paths, x, sheet.spec.eaves_m)))
    return delta


def make(house, parsed, key, cfg):
    """Проверить эталон варианта до назначения семейства и создания запроса."""
    try:
        sheet, plan, stats = _project(house, parsed, cfg)
        sample = Sample(id=key, source=Source.SYNTHETIC, split=Split.TRAIN, plan=plan, sheet=sheet)
        check.valid(sheet, "source", cfg)
        check.fixed(sheet)
        windows = [e for f in sheet.facades for e in f.elements if e.cls == ElementClass.WINDOW]
        sizes = {(round(e.w_m, 6), round(e.h_m, 6)) for e in windows}
        require(len(sizes) <= tokens.window_types(cfg), "window_types")
        c = house["c"]
        stats.update(
            openings=sum(len(f.elements) for f in sheet.facades),
            windows=len(windows),
            sizes=len(sizes),
            zones=sum(len(f.zones) for f in sheet.facades),
            roof_form=c.get("gableForm")
            or (
                "shift"
                if c["roof"] == RoofKind.GABLE and c.get("ridgeAt", 0.5) != 0.5
                else c["roof"]
            ),
            roof_error_m=_roof_error(house, sheet),
            unsupported=["decor", "yard", "decks", "roof_mesh"],
            modes={mode: _read(sample, parsed[mode], mode, cfg) for mode in Mode},
        )
        return sample, stats
    except Reject:
        raise
    except ValueError as exc:
        raise Reject("projection:" + type(exc).__name__) from exc
