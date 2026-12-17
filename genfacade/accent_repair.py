"""Ограниченная привязка акцентной отделки к опорам до повтора шага 4 (gf#688).

Правится только одна прямоугольная зона accent на обычной стене при единственной жёсткой
ошибке её обрыва: один-два края по одной оси сдвигаются к опорам валидатора не дальше предела.
Кандидат принимается, только если лист и SVG полностью годны, а покрытие стены не уменьшилось;
иначе возвращается исходный лист.
"""

from enum import StrEnum
from itertools import product
from typing import NamedTuple
from xml.etree import ElementTree

import shapely

from genfacade import validate
from genfacade.config import Config
from genfacade.render.svg import sheet_svg
from genfacade.schema import (
    EPS,
    FacadeSheet,
    MaterialZone,
    Rule,
    SideFacade,
    ZoneRole,
)
from genfacade.validate import errors, validate_svg

Box = tuple[float, float, float, float]


class Axis(StrEnum):
    X = "x"
    Y = "y"


class Target(NamedTuple):
    k: int
    zone_index: int
    box: Box


class Candidate(NamedTuple):
    k: int
    zone_index: int
    axis: Axis
    box: Box

    def shift(self, old: Box) -> tuple[float, float]:
        if self.axis is Axis.X:
            return (self.box[0] - old[0], self.box[2] - old[2])
        return (self.box[1] - old[1], self.box[3] - old[3])


def _rect_box(zone: MaterialZone) -> Box | None:
    """Границы строго прямоугольной осевой зоны; другая форма — отказ."""
    pts = zone.shape
    if len(pts) != 4:
        return None
    xs, ys = {x for x, _ in pts}, {y for _, y in pts}
    if len(xs) != 2 or len(ys) != 2:
        return None
    box = (min(xs), min(ys), max(xs), max(ys))
    corners = {(box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3])}
    shape = shapely.Polygon(pts)
    if set(pts) != corners or not shape.is_valid or shape.area <= EPS:
        return None
    return box


def _unanchored(f: SideFacade, sheet: FacadeSheet, cfg: Config) -> list[tuple[int, Box]] | None:
    out = []
    for zi, z in enumerate(f.zones):
        if z.role is not ZoneRole.ACCENT:
            continue
        box = _rect_box(z)
        if box is None:
            return None
        if not validate.anchored(box, f, sheet.spec, cfg.checks):
            out.append((zi, box))
    return out


def _target(sheet: FacadeSheet, cfg: Config) -> Target | None:
    """Единственная зона accent с обрывом при единственной жёсткой ошибке и без частей."""
    if any(f.runs for f in sheet.facades):
        return None
    bad = errors(validate.validate(sheet, cfg.checks))
    if len(bad) != 1 or bad[0].rule is not Rule.FINISH:
        return None
    found: list[Target] = []
    for k, f in enumerate(sheet.facades):
        boxes = _unanchored(f, sheet, cfg)
        if boxes is None:
            return None
        found.extend(Target(k, zi, box) for zi, box in boxes)
    return found[0] if len(found) == 1 else None


def _edge_options(old: float, supports: set[float], limit: float) -> list[float]:
    return [old] + sorted(s for s in supports if EPS < abs(s - old) <= limit + EPS)


def _replace_edges(old: Box, axis: Axis, v0: float, v1: float) -> Box:
    if axis is Axis.X:
        return (v0, old[1], v1, old[3])
    return (old[0], v0, old[2], v1)


def _in_wall(box: Box, f: SideFacade, cfg: Config) -> bool:
    wall = shapely.Polygon(f.silhouette or [])
    width, height = box[2] - box[0], box[3] - box[1]
    eps = cfg.checks.eps_m
    return (width > eps and height > eps
            and wall.buffer(EPS).covers(shapely.box(*box)))


def _order_key(cand: Candidate, old: Box) -> tuple[float, str, Box]:
    return (round(sum(abs(d) for d in cand.shift(old)), 9), cand.axis.value, cand.box)


def _candidates(target: Target, f: SideFacade, sheet: FacadeSheet, cfg: Config) -> list[Candidate]:
    xs, ys = validate.supports(f, sheet.spec)
    limit = cfg.models.layout.accent_repair_max_shift_m
    out: list[Candidate] = []
    for axis, old, at in ((Axis.X, (target.box[0], target.box[2]), xs),
                          (Axis.Y, (target.box[1], target.box[3]), ys)):
        opts0 = _edge_options(old[0], at, limit)
        opts1 = _edge_options(old[1], at, limit)
        for v0, v1 in product(opts0, opts1):
            box = _replace_edges(target.box, axis, v0, v1)
            if box != target.box and _in_wall(box, f, cfg):
                out.append(Candidate(target.k, target.zone_index, axis, box))
    return sorted(out, key=lambda cand: _order_key(cand, target.box))


def _uncovered(f: SideFacade) -> float:
    wall = shapely.Polygon(f.silhouette or [])
    shapes = [shapely.make_valid(shapely.Polygon(z.shape)) for z in f.zones]
    covered = shapely.unary_union(shapes) if shapes else shapely.GeometryCollection()
    return wall.difference(covered).area


def _apply(sheet: FacadeSheet, cand: Candidate) -> FacadeSheet:
    facades = list(sheet.facades)
    f = facades[cand.k]
    zones = list(f.zones)
    z = zones[cand.zone_index]
    zones[cand.zone_index] = MaterialZone.rect(z.role, z.material, cand.box)
    facades[cand.k] = f.model_copy(update={"zones": zones})
    return sheet.model_copy(update={"facades": facades})


def _clean(sheet: FacadeSheet, cfg: Config) -> bool:
    if errors(validate.validate(sheet, cfg.checks)):
        return False
    try:
        svg = sheet_svg(sheet, cfg, annotations=False)
    except (ElementTree.ParseError, KeyError, ValueError):
        return False
    return not errors(validate_svg(svg, sheet, cfg.checks))


def _area(box: Box) -> float:
    return (box[2] - box[0]) * (box[3] - box[1])


def _record(trace: dict, target: Target, cand: Candidate, result: FacadeSheet) -> None:
    trace.update(applied=True, axis=cand.axis.value,
                 side=result.facades[cand.k].side.index, zone_index=cand.zone_index,
                 deltas_m=list(cand.shift(target.box)),
                 area_delta_m2=_area(cand.box) - _area(target.box))


def _search(sheet: FacadeSheet, cfg: Config, target: Target, trace: dict) -> FacadeSheet | None:
    f = sheet.facades[target.k]
    before = _uncovered(f)
    limit = cfg.models.layout.accent_repair_max_candidates
    for cand in _candidates(target, f, sheet, cfg):
        if trace["checked_candidates"] >= limit:
            break
        trace["checked_candidates"] += 1
        result = _apply(sheet, cand)
        if _uncovered(result.facades[cand.k]) > before + EPS:
            continue
        if _clean(result, cfg):
            _record(trace, target, cand, result)
            return result
    trace["reverted"] = True
    return None


def repair(
    sheet: FacadeSheet, cfg: Config, *, part: bool = False,
) -> tuple[FacadeSheet, dict]:
    """Получить полностью проверенную правку акцента либо вернуть исходный лист."""
    trace = {"enabled": cfg.models.layout.accent_repair, "checked_candidates": 0,
             "applied": False, "reverted": False}
    if not trace["enabled"] or part:
        return sheet, trace
    target = _target(sheet, cfg)
    if target is None:
        return sheet, trace
    result = _search(sheet, cfg, target, trace)
    return (sheet if result is None else result), trace
