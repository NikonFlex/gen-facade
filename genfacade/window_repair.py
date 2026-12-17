"""Локальная коррекция свободного окна до повтора шага 4 (gf#683).

Поддержаны горизонтальные конфликты прямоугольников. Не меняем словарь, высоту и размер.
Учитываем координаты всех связанных деталей. При отсутствии полного решения возвращаем
исходный лист. Гарантия — остановка, а не исправимость произвольного ответа модели.
"""

from collections.abc import Iterator
from typing import NamedTuple
from xml.etree import ElementTree

from genfacade import parts, window_shape
from genfacade.config import Checks, Config
from genfacade.render.svg import facade_svg, pen_for, sheet_svg
from genfacade.schema import (
    EPS,
    Element,
    ElementClass,
    FacadeSheet,
    FixedField,
    OpeningKind,
    Rule,
    SideFacade,
    VariantKind,
)
from genfacade.validate import errors, in_zone, opening_owners, overlap_pairs, svg_sheet, validate

# Последняя компонента — второй объект пары или номер запрета. Не разбираем текст сообщения.
Key = tuple[Rule, int | None, str | None, str | int | None]
Span = tuple[float, float]


class Defects(NamedTuple):
    sheet: set[Key]
    svg: set[Key]

    def size(self) -> int:
        return len(self.sheet | self.svg)

    def improves(self, previous: "Defects") -> bool:
        return (self.sheet <= previous.sheet and self.svg <= previous.svg
                and self.size() < previous.size())


def _keys(sheet: FacadeSheet, cfg: Checks) -> set[Key]:
    bad = errors(validate(sheet, cfg))
    out: set[Key] = set()
    for v in bad:
        if v.rule not in (Rule.OVERLAP, Rule.FORBIDDEN):
            out.add((v.rule, v.side, v.element, None))
    for f in sheet.facades:
        side = f.side.index
        if any(v.side == side and v.rule is Rule.OVERLAP for v in bad):
            out.update((Rule.OVERLAP, side, a.id, b.id)
                       for a, b in overlap_pairs(f, opening_owners(f), cfg))
        blocked = {v.element for v in bad if v.side == side and v.rule is Rule.FORBIDDEN}
        out.update((Rule.FORBIDDEN, side, e.id, j) for e in f.elements if e.id in blocked
                   for j, z in enumerate(f.side.forbidden) if in_zone(e, z, cfg))
    return out


def _draw(sheet: FacadeSheet, cfg: Config, part: bool) -> str:
    if not part:
        return sheet_svg(sheet, cfg, annotations=False)
    # Группа участков одной этажности не обязана образовывать замкнутый контур.
    # Проверяем каждую развёртку. Окончательный SVG проверяется после сборки дома.
    pen = pen_for(sheet, cfg)
    return "<svg>" + "".join(facade_svg(f, pen) for f in sheet.facades) + "</svg>"


def _check(sheet: FacadeSheet, cfg: Config, part: bool) -> Defects:
    current = _keys(sheet, cfg.checks)
    try:
        drawn = svg_sheet(_draw(sheet, cfg, part), sheet)
    except (ElementTree.ParseError, KeyError, ValueError):
        return Defects(current, {(Rule.SVG_PARSE, None, None, None)})
    return Defects(current, _keys(drawn, cfg.checks))


def locked_windows(f: SideFacade, cfg: Checks) -> set[str]:
    """Явная фиксация имеет приоритет, даже когда свободное окно точно совпало с заданным."""
    locked = {e.id for e in f.elements if e.fixed}
    taken: set[str] = set()
    for opening in f.side.openings:
        if opening.kind is not OpeningKind.WINDOW:
            continue
        o = parts.clamped(opening, f.runs)
        matches = [e for e in f.elements if e.cls is ElementClass.WINDOW and e.floor == 1
                   and e.id not in taken and abs(e.x_m - o.x_m) <= cfg.eps_m
                   and abs(e.w_m - o.width_m) <= cfg.eps_m]
        if matches:
            taken.add(min(matches, key=lambda e: FixedField.X not in e.fixed).id)
    return locked | taken


def _intervals(f: SideFacade, w: Element, family: list[Element]) -> list[Span]:
    """Запрещённые открытые интервалы для левого края окна. На границе касание допустимо."""
    owner = opening_owners(f)
    spans: list[Span] = []
    for child in family:
        dx = child.x_m - w.x_m
        for other in f.elements:
            if other.id not in owner or owner[other.id] == w.id:
                continue
            if min(child.y_m + child.h_m, other.y_m + other.h_m) <= max(child.y_m, other.y_m):
                continue
            spans.append((other.x_m - child.w_m - dx, other.x_m + other.w_m - dx))
    for z in f.side.forbidden:
        if z.y0_m is None or z.y1_m is None:
            if (w.floor or 1) == 1:
                spans.append((z.x0_m - w.w_m, z.x1_m))
        elif min(z.y1_m, w.y_m + w.h_m) > max(z.y0_m, w.y_m):
            spans.append((z.x0_m - w.w_m, z.x1_m))
    return spans


def _positions(f: SideFacade, w: Element, family: list[Element]) -> list[float]:
    mid = w.x_m + w.w_m / 2
    run = next((r for r in f.runs if r.x0_m <= mid < r.x1_m), None)
    if f.runs and run is None:
        return []
    lo = (run.x0_m if run else 0.0) + w.x_m - min(e.x_m for e in family)
    hi = (run.x1_m if run else f.side.length_m) + w.x_m - max(e.x_m + e.w_m for e in family)
    blocked = _intervals(f, w, family)
    # Ближайшая точка к недопустимому x — конец одного из интервалов либо граница стены.
    points = {lo, hi} | {x for span in blocked for x in span}
    valid = [x for x in points if lo <= x <= hi and abs(x - w.x_m) > EPS
             and not any(a + EPS < x < b - EPS for a, b in blocked)]
    return sorted(valid, key=lambda x: (abs(x - w.x_m), x))


class Move(NamedTuple):
    k: int
    window: Element
    x: float

    def apply(self, sheet: FacadeSheet) -> FacadeSheet:
        walls = list(sheet.facades)
        f = walls[self.k]
        owner = opening_owners(f)
        dx = self.x - self.window.x_m
        moved = [e.model_copy(update={"x_m": self.x if e.id == self.window.id else e.x_m + dx})
                 if owner.get(e.id) == self.window.id else e for e in f.elements]
        walls[self.k] = f.model_copy(update={"elements": moved})
        return sheet.model_copy(update={"facades": walls})

    def record(self, sheet: FacadeSheet) -> dict:
        return {"side": sheet.facades[self.k].side.index, "element": self.window.id,
                "from_x_m": self.window.x_m, "to_x_m": self.x, "dx_m": self.x - self.window.x_m}


def _moves(sheet: FacadeSheet, bad: Defects, cfg: Checks) -> Iterator[Move]:
    for k, f in enumerate(sheet.facades):
        owner = opening_owners(f)
        involved = {owner[e] for _, side, a, b in bad.sheet | bad.svg if side == f.side.index
                    for e in (a, b) if isinstance(e, str) and e in owner}
        locked = locked_windows(f, cfg)
        for w in f.elements:
            if w.cls is not ElementClass.WINDOW or w.id not in involved or w.id in locked:
                continue
            if window_shape.kind(w) in (VariantKind.ARCH, VariantKind.OVAL, VariantKind.SLOPE):
                continue
            family = [e for e in f.elements if owner.get(e.id) == w.id]
            if any(e.fixed for e in family):
                continue
            for x in _positions(f, w, family):
                yield Move(k, w, x)


def _search(sheet: FacadeSheet, bad: Defects, cfg: Config, trace: dict,
            part: bool) -> FacadeSheet | None:
    limit = cfg.models.layout.window_repair_max_candidates
    for _ in range(bad.size()):
        for move in _moves(sheet, bad, cfg.checks):
            if trace["checked_candidates"] >= limit:
                return None
            trace["checked_candidates"] += 1
            candidate = move.apply(sheet)
            after = _check(candidate, cfg, part)
            # У отделки и общих нарушений нет идентификатора на каждый объект. Не принимаем
            # промежуточный шаг с таким остатком: по одному имени правила новизну не доказать.
            if any(rule not in (Rule.OVERLAP, Rule.FORBIDDEN, Rule.OUTSIDE, Rule.SLOPE)
                   for rule, *_ in after.sheet | after.svg):
                continue
            if after.improves(bad):
                trace["moves"].append(move.record(sheet))
                if not after.size():
                    return candidate
                sheet, bad = candidate, after
                break
        else:
            return None
    return None


def repair(sheet: FacadeSheet, cfg: Config, *, part: bool = False) -> tuple[FacadeSheet, dict]:
    """Получить полностью проверенную правку либо вернуть исходный лист с диагностикой."""
    enabled = cfg.models.layout.window_repair
    bad = _check(sheet, cfg, part)
    trace = {"enabled": enabled, "initial_errors": bad.size(), "final_errors": bad.size(),
             "accepted_steps": 0, "checked_candidates": 0, "moves": [], "reverted": False}
    if not enabled or not bad.size():
        return sheet, trace
    result = _search(sheet, bad, cfg, trace, part)
    if result is None:
        trace["reverted"] = bool(trace["moves"])
        trace["moves"] = []
        return sheet, trace
    trace.update(final_errors=0, accepted_steps=len(trace["moves"]))
    return result, trace
