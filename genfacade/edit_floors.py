"""Перестройка этажей готового листа с сохранением проёмов оставшихся этажей."""

import shapely

from genfacade import entrance_gable, parts, restyle, roof
from genfacade.config import Config
from genfacade.schema import (
    EPS,
    Element,
    ElementClass,
    FacadeSheet,
    HouseSpec,
    MaterialZone,
    PaletteRole,
    Plan,
    SideFacade,
    Source,
    WallRun,
    ZoneRole,
)
from genfacade.unfold import plan_corners, unfold


def rebuild(sheet: FacadeSheet, old: HouseSpec, cfg: Config) -> FacadeSheet:
    sides = [f.side for f in sheet.facades]
    plan = Plan(walls=[], sides=sides, outline=plan_corners(sides), wings=sheet.wings,
                scale_m_per_px=1, source=Source.MANUAL)
    runs = parts.runs(sheet.spec, plan, cfg.plan.parts)
    walls = [_resize(f, spans, old, sheet.spec)
             for f, spans in zip(sheet.facades, runs, strict=True)]
    resized = unfold(sheet.model_copy(update={"facades": walls, "wall_gables": []}))
    rebuilt = restyle.refresh_roofs(resized, cfg)
    return roof.with_covered(entrance_gable.chosen(rebuilt, cfg.plan.parts))


def _spans(wall: SideFacade, spec: HouseSpec) -> list[WallRun]:
    return wall.runs or [WallRun(x0_m=0, x1_m=wall.side.length_m, part=0,
                                 floors=spec.floors, eaves_m=spec.eaves_m)]


def _overlaps(e: Element, run: WallRun) -> bool:
    return min(e.x_m + e.w_m, run.x1_m) - max(e.x_m, run.x0_m) > EPS


def _resize(wall: SideFacade, runs: list[WallRun], old: HouseSpec, spec: HouseSpec) -> SideFacade:
    updated = wall.model_copy(update={"runs": runs})
    spans = _spans(updated, spec)
    previous = _spans(wall, old)
    # Фронтон прежней крыши не становится жилым этажом при надстройке.
    attic = {e.id for e in wall.elements if e.cls is ElementClass.WINDOW
             and (e.floor is None or roof.under_roof(e, old.floors))}
    result = []
    for e in wall.elements:
        if e.cls is ElementClass.CORNICE or e.id in attic or e.parent in attic:
            continue
        limits = [r for r in spans if _overlaps(e, r)]
        if not limits or any(e.y_m + e.h_m > r.eaves_m + EPS or (e.floor or 1) > r.floors
                             for r in limits):
            continue
        result.append(e)
        if e.cls is ElementClass.WINDOW and e.floor == 1:
            start = min(r.floors for r in previous if _overlaps(e, r))
            stop = min(r.floors for r in limits)
            result.extend(_row(wall, e, spec, range(start + 1, stop + 1)))
    result.extend(_cornices(wall, spans))
    return updated.model_copy(update={"elements": result, "zones": _zones(wall, spans, spec, old)})


def _row(wall: SideFacade, window: Element, spec: HouseSpec, floors: range) -> list[Element]:
    """Повторяем окно вместе с признаками отделки, привязки плана остаются внизу."""
    row = [window, *(e for e in wall.elements if e.parent == window.id)]
    levels = spec.floor_levels()
    return [e.model_copy(update={
        "id": f"{e.id}_floor{floor}", "floor": floor, "fixed": [],
        "parent": f"{window.id}_floor{floor}" if e.parent else None,
        "y_m": e.y_m + levels[floor - 1] - levels[0]})
        for floor in floors for e in row]


def _cornices(wall: SideFacade, spans: list[WallRun]) -> list[Element]:
    cornice = next((e for e in wall.elements if e.cls is ElementClass.CORNICE), None)
    if cornice is None:
        return []
    return [cornice.model_copy(update={
        "id": f"{cornice.id}_{i}" if i else cornice.id, "floor": r.floors,
        "x_m": r.x0_m, "w_m": r.x1_m - r.x0_m, "y_m": r.eaves_m - cornice.h_m})
        for i, r in enumerate(spans)]


def _zones(wall: SideFacade, spans: list[WallRun], spec: HouseSpec,
           old: HouseSpec) -> list[MaterialZone]:
    materials = {z.role: z.material for z in wall.zones}
    main = materials.get(ZoneRole.MAIN, PaletteRole.MAIN.value)
    plinth = materials.get(ZoneRole.PLINTH, PaletteRole.PLINTH.value)
    zones = []
    for r in spans:
        if spec.plinth_m > EPS:
            zones.append(MaterialZone.rect(ZoneRole.PLINTH, plinth,
                                           (r.x0_m, 0, r.x1_m, spec.plinth_m)))
        zones.append(MaterialZone.rect(ZoneRole.MAIN, main,
                                       (r.x0_m, spec.plinth_m, r.x1_m, r.eaves_m)))
        zones.extend(_details(wall, r, old))
    return zones


def _details(wall: SideFacade, span: WallRun, old: HouseSpec) -> list[MaterialZone]:
    """Полосы до карниза растут со стеной, остальные вставки обрезаются по новой границе."""
    result = []
    bounds = shapely.box(span.x0_m, 0, span.x1_m, span.eaves_m)
    previous = _spans(wall, old)
    for zone in wall.zones:
        if zone.role not in (ZoneRole.ACCENT, ZoneRole.BAND):
            continue
        shape = shapely.Polygon(zone.shape)
        left, _, right, top = shape.bounds
        if zone.role is ZoneRole.BAND and (left > span.x0_m + EPS or right < span.x1_m - EPS):
            continue
        if any(abs(top - r.eaves_m) < EPS and r.x0_m <= (left + right) / 2 <= r.x1_m
               for r in previous):
            shape = shapely.Polygon([(x, max(top, span.eaves_m) if y == top else y)
                                     for x, y in zone.shape])
        for piece in shapely.get_parts(shape.intersection(bounds)):
            if isinstance(piece, shapely.Polygon) and piece.area > EPS:
                result.append(zone.model_copy(update={"shape": list(piece.exterior.coords)[:-1]}))
    return result
