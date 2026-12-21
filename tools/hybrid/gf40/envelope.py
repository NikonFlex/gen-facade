"""Два контрастных задания на одном каркасе. Источник метрик — обратное чтение SVG."""
import json
from pathlib import Path
from typing import NamedTuple

import shapely

from genfacade import config
from genfacade.datasets import store
from genfacade.render.svg import sheet_svg
from genfacade.schema import (
    OPENINGS,
    ElementClass,
    Material,
    MaterialZone,
    Source,
    WindowGrid,
    ZoneRole,
)
from genfacade.validate import errors, svg_sheet, validate
from tools.hybrid.gf40.transfer import strict

PALETTE = {"plaster": "#f0e9d8", "wood": "#ac693c", "brick": "#913e2e", "metal": "#34444c"}
GRIDS = (WindowGrid.NONE, WindowGrid.CASEMENT, WindowGrid.COLONIAL)
MARGINS = (20, 45, 80, 120, 180, 260)
ROOMS = Path(__file__).with_name("rooms.json")
REQUESTS = (
    ("Отделай дом светлой штукатуркой. Выдели деревом главный вход. "
     "В окнах оставь только вертикальные деления.", "entry", "plaster", "wood", GRIDS[1]),
    ("Хочу кирпичный дом. Подчеркни тёмным металлом самое широкое окно гостиной "
     "первого этажа (при равенстве меньший номер). На окнах нужна равномерная сетка.",
     "living", "brick", "metal", GRIDS[2]),
)


class Task(NamedTuple):
    name: str
    base: object
    cfg: object
    anchors: dict
    request: str
    witness: dict
    budget: tuple


def prepare(root):
    return root, strict(root), json.loads(ROOMS.read_text()), config.load()


def anchors(base, zones):
    result = {}
    for f in base.facades:
        for e in f.elements:
            if e.cls not in OPENINGS or e.floor != 1:
                continue
            x = e.x_m + e.w_m / 2
            # Студия и FacadeSheet идут в разные стороны от входной стены.
            wall = (-f.side.index) % len(base.facades)
            uses = [z["use"] for z in zones if z["wall"] == wall
                    and z["floor"] == 1 and z["from"] < x < z["to"]]
            if e.cls == ElementClass.WINDOW:
                role, = uses
            else:
                role = "entry" if f.side.has_entrance else "exit"
            result[f"P{len(result)+1}"] = (f.side.index, e, role)
    return result


def region(f, spec, opening, margin):
    left = max(0, opening.x_m - margin / 100)
    right = min(f.side.length_m, opening.x_m + opening.w_m + margin / 100)
    # Граница акцента не должна резать соседнее окно ни на одном этаже.
    bounds = [(e.x_m, e.x_m + e.w_m) for e in f.elements if e.cls in OPENINGS]
    for _ in bounds:
        for a, b in bounds:
            if a < left < b:
                left = a
            if a < right < b:
                right = b
    return MaterialZone.rect(ZoneRole.ACCENT, "accent", (left, spec.plinth_m, right, spec.eaves_m))


def draw(task, action):
    sheet = task.base.model_copy(deep=True)
    spec = sheet.spec
    spec.materials = [m for m in spec.materials if m.id not in ("main", "accent")]
    for field in ("main", "accent"):
        kind = action[field]
        spec.materials.append(Material(id=field, kind=kind, color=PALETTE[kind]))
    side, opening, _ = task.anchors[action["anchor"]]
    spec.window_grid = WindowGrid(action["grid"])
    for f in sheet.facades:
        f.zones = [z for z in f.zones if z.role in (ZoneRole.MAIN, ZoneRole.PLINTH)]
        if f.side.index == side:
            f.zones.append(region(f, spec, opening, action["margin"]))
        for e in f.elements:
            if e.cls == ElementClass.WINDOW:
                e.variant.muntin = spec.window_grid
    return sheet


def net(f, zone):
    holes = [shapely.box(e.x_m, e.y_m, e.x_m + e.w_m, e.y_m + e.h_m)
             for e in f.elements if e.cls in OPENINGS]
    return shapely.Polygon(zone.shape).difference(shapely.union_all(holes)).area


def briefs(ctx, name):
    root, _, rooms, cfg = ctx
    base = store.read(root, Source.SYNTHETIC, name).sheet
    points = anchors(base, rooms[name])
    for index, (text, role, main, accent, grid) in enumerate(REQUESTS):
        anchor = max((k for k in points if points[k][2] == role), key=lambda k: points[k][1].w_m)
        side, opening, _ = points[anchor]
        f = next(f for f in base.facades if f.side.index == side)
        margin = MARGINS[(int(name[1:]) + index * 3) % len(MARGINS)]
        goal = net(f, region(f, base.spec, opening, margin))
        limits = round(goal * .9, 2), round(goal * 1.1, 2)
        prompt = f"{text} Чистая площадь акцента {limits[0]}–{limits[1]} м². Проёмы сохранить."
        witness = dict(anchor=anchor, main=main, accent=accent, grid=grid, margin=margin)
        yield Task(f"{name}-{role}", base, cfg, points, prompt, witness, limits)


def signatures(sheet):
    return sorted((f.side.index, e.cls, e.floor, *(round(x, 5) for x in
                   (e.x_m, e.y_m, e.w_m, e.h_m))) for f in sheet.facades
                  for e in f.elements if e.cls in OPENINGS)


def preserved(before, after):
    return signatures(before) == signatures(after)


def check(task, sheet, anchor):
    ref = task.witness
    side, opening, _ = task.anchors[ref["anchor"]]
    f, zone = next((f, z) for f in sheet.facades for z in f.zones if z.role == ZoneRole.ACCENT)
    area = round(net(f, zone), 3)
    kinds = {m.id: m.kind for m in sheet.spec.materials}
    surface = shapely.Polygon(zone.shape)
    covers = surface.buffer(1e-5).covers(shapely.box(opening.x_m, opening.y_m,
                          opening.x_m + opening.w_m, opening.y_m + opening.h_m))
    panes = [e.variant.muntin for g in sheet.facades for e in g.elements
             if e.cls == ElementClass.WINDOW]
    covered = f.side.index == side and bool(covers)
    criteria = dict(main=kinds["main"] == ref["main"], accent=kinds[zone.material] == ref["accent"],
                    grid=bool(panes) and all(p == ref["grid"] for p in panes),
                    anchor=covered and anchor == ref["anchor"],
                    area=task.budget[0] <= area <= task.budget[1])
    violations = [v.rule for v in errors(validate(sheet, task.cfg.checks))]
    safe = preserved(task.base, sheet) and not violations
    return dict(area=area, covered=covered, criteria=criteria, violations=violations, safe=safe,
                success=safe and all(criteria.values()),
                score=sum(criteria.values()) if safe else -1)


def assess(task, action):
    choices = dict(main=PALETTE, accent=PALETTE, margin=MARGINS, grid=GRIDS, anchor=task.anchors)
    if not isinstance(action, dict) or set(action) != set(choices) or any(
            action[k] not in tuple(options) for k, options in choices.items()):
        return dict(error="schema", success=False, score=-1)
    sheet = draw(task, action)
    svg = sheet_svg(sheet, task.cfg)
    return check(task, svg_sheet(svg, sheet), action["anchor"])
