"""Дом из частей разной высоты (gf#322, `facade: Части дома`).

Часть — прямоугольное крыло контура (`Plan.wings`, шаг 2) со своей этажностью и карнизом; отделка,
цоколь и стиль — общие, из HouseSpec. Шаг 3 делит каждую сторону плана на участки по частям
(`WallRun`) и рисует силуэт стены ступенями. Высота — свойство части, поэтому на выпуклом углу
высоты двух стен одной части совпадают по построению, а на стыке частей нижняя стена упирается в
более высокую.

Модель шага 4 стену из частей не видит: каждый участок — своя стена длиной с участок и с параметрами
своей части, как прямоугольный дом (`sub_sheets`); раскладки участков собирает `merge`. Так модель
остаётся той же, переобучение не нужно.

Кратчайший путь: два уровня — главная (самая большая) часть и нижние части. Крыша над частями пока
плоская (`roof.builds`).
"""

from typing import NamedTuple

import shapely

from genfacade.config import Parts
from genfacade.plan.wings import SNAP, edge_runs, wings
from genfacade.schema import (
    EPS,
    Element,
    FacadeSheet,
    HouseSpec,
    MaterialZone,
    Opening,
    OpeningKind,
    Plan,
    Point,
    Polygon,
    Rect,
    Refusal,
    Refused,
    Roof,
    RoofKind,
    Side,
    SideFacade,
    WallRun,
    ZoneRole,
)
from genfacade.unfold import unfold


class Level(NamedTuple):
    """Этажность и карниз части."""

    floors: int
    eaves_m: float


def levels(spec: HouseSpec, plan: Plan, rule: Parts | None = None) -> list[Level]:
    """Этажность и карниз каждого крыла плана. Главное — самое большое (первое из равных) — как
    у дома. Нижнее — нетолстое и небольшое крыло (rule): меньше `ratio` площади главного и не
    уже `wing_min_m`; этажей у него `spec.wing_floors`, а без него — на `drop_floors` меньше.
    Без rule нижнее — любое неглавное крыло с `wing_floors`."""
    sizes = [_area(w) for w in plan.wings]
    main = main_wing(plan.wings)
    below = spec.wing_floors if spec.wing_floors is not None else (
        spec.floors - (rule.drop_floors if rule else 0))
    out = []
    for k, w in enumerate(plan.wings):
        lower = k != main and _minor(w, sizes[main], rule)
        out.append(level(spec, max(1, min(below, spec.floors)) if lower else spec.floors))
    return out


def main_wing(wings: list[Rect]) -> int:
    """Номер главного крыла — наибольшего по площади (первого из равных); без крыльев — 0."""
    sizes = [_area(w) for w in wings]
    return sizes.index(max(sizes)) if sizes else 0


def level(spec: HouseSpec, floors: int) -> Level:
    """Карниз части в `floors` этажей: верх её последнего этажа и тот же запас, что у дома."""
    rise = spec.eaves_m - spec.floor_levels()[-1]
    return Level(floors, spec.floor_levels()[floors] + rise)


def _area(w: Rect) -> float:
    return (w.x1_m - w.x0_m) * (w.y1_m - w.y0_m)


def _minor(w: Rect, main_area: float, rule: Parts | None) -> bool:
    if rule is None:
        return True
    narrow = min(w.x1_m - w.x0_m, w.y1_m - w.y0_m)
    return _area(w) < rule.ratio * main_area and narrow >= rule.wing_min_m


def runs(spec: HouseSpec, plan: Plan, rule: Parts | None = None) -> list[list[WallRun]]:
    """Участки каждой стороны по частям; все пусты, если у частей одна высота — дом без ступеней."""
    return stepped_runs(plan, levels(spec, plan, rule))


def stepped_runs(plan: Plan, found: list[Level]) -> list[list[WallRun]]:
    """Участки сторон по заданным этажности и карнизу крыльев (`levels` — по правилу, разметка
    реального дома — по листу); у частей одной высоты участков нет."""
    if len({lv.eaves_m for lv in found}) <= 1:
        return [[] for _ in plan.sides]
    ring = plan.outline
    return [side_runs(s.index, s.length_m, ring[i], ring[(i + 1) % len(ring)], plan.wings, found)
            for i, s in enumerate(plan.sides)]


class Span(NamedTuple):
    """Участок стороны на крыле: [x0, x1] вдоль стороны слева направо снаружи, номер крыла."""

    x0: float
    x1: float
    part: int


def side_spans(index: int, length: float, a: Point, b: Point, wings: list[Rect]) -> list[Span]:
    """Крылья вдоль стороны ab слева направо снаружи (x = длина − t); они должны покрыть сторону
    без щелей, границы соседних участков — одно число. Высоты не знает: нужна и дому из частей
    разной высоты (`side_runs`), и дому одной высоты (крыша по крыльям, `roof._wing_house`)."""
    along = edge_runs(a, b, wings)  # по возрастанию t от начала стороны
    starts = [0.0, *(t1 for _, _, t1 in along)]
    whole = bool(along) and all(abs(t0 - end) <= EPS for (_, t0, _), end in zip(
        along, starts, strict=False)) and abs(starts[-1] - length) <= EPS
    if not whole:
        raise ValueError(f"части дома не покрывают сторону {index}: {along}")
    ordered = list(reversed(along))
    xs = [0.0, *(length - t0 for _, t0, _ in ordered)]
    return [Span(x0 + 0.0, x1, k) for (k, _, _), x0, x1 in zip(ordered, xs[:-1], xs[1:],
                                                            strict=True)]


def side_runs(index: int, length: float, a: Point, b: Point, wings: list[Rect],
              found: list[Level]) -> list[WallRun]:
    """Участки стороны ab по частям с их этажностью и карнизом (`side_spans`)."""
    return [WallRun(x0_m=s.x0, x1_m=s.x1, part=s.part, floors=found[s.part].floors,
                    eaves_m=found[s.part].eaves_m)
            for s in side_spans(index, length, a, b, wings)]


def cut(w: Rect, lines: list[tuple[bool, float]], tol: float) -> list[Rect]:
    """Крыло w по линиям разреза: x = c (True) и y = c (False); близкие линии — одна, у края — нет.
    Линия режет любое крыло, что её пересекает: ступень карниза — виртуальные крылья листа
    (gf#422), разрез разметки — части одной высоты под разными крышами (gf#460)."""
    pieces = [w]
    for vertical in (True, False):
        lo, hi = (w.x0_m, w.x1_m) if vertical else (w.y0_m, w.y1_m)
        cs = sorted(c for v, c in lines if v == vertical and lo + tol < c < hi - tol)
        groups: list[list[float]] = []
        for c in cs:
            if groups and c - groups[-1][-1] <= tol:
                groups[-1].append(c)
            else:
                groups.append([c])
        edges = [lo, *(round(sum(g) / len(g), SNAP) + 0.0 for g in groups), hi]
        pieces = [Rect(x0_m=a, y0_m=p.y0_m, x1_m=b, y1_m=p.y1_m) if vertical
                  else Rect(x0_m=p.x0_m, y0_m=a, x1_m=p.x1_m, y1_m=b)
                  for p in pieces for a, b in zip(edges[:-1], edges[1:], strict=True)]
    return pieces


def _span_run(x0: float, x1: float, runs: list[WallRun]) -> WallRun:
    """Участок стены с большей долей отрезка [x0, x1] (при равных — левый)."""
    share = [(min(x1, r.x1_m) - max(x0, r.x0_m), -j) for j, r in enumerate(runs)]
    return runs[-max(share)[1]]


def home_run(o: Opening, runs: list[WallRun]) -> WallRun:
    """Участок, которому принадлежит проём плана: с большей долей проёма (при равных — левый).
    Проём на границе частей не бракуется, а отдаётся одной из них."""
    return _span_run(o.x_m, o.x_m + o.width_m, runs)


def clamped(o: Opening, runs: list[WallRun]) -> Opening:
    """Проём плана, каким его ставит модель: у стены из частей — внутри своего участка; доля за
    границей отрезана, у стены без участков проём как в плане."""
    if not runs:
        return o
    home = home_run(o, runs)
    x0, x1 = max(o.x_m, home.x0_m), min(o.x_m + o.width_m, home.x1_m)
    return o.model_copy(update={"x_m": x0, "width_m": x1 - x0})


def stepped(sheet: FacadeSheet) -> bool:
    return any(f.runs for f in sheet.facades)


def sheet_wings(plan: Plan) -> list[Rect]:
    """Крылья плана в координатах углов листа: сторона 0 листа начинается в (0, 0), а в плане — в
    первой вершине контура; сдвиг и есть разница (gf#322)."""
    ox, oy = plan.outline[0]

    def moved(v: float, origin: float) -> float:
        return round(v - origin, SNAP) + 0.0  # как округляет `wings`: без хвостов float в листе

    return [Rect(x0_m=moved(w.x0_m, ox), y0_m=moved(w.y0_m, oy),
                 x1_m=moved(w.x1_m, ox), y1_m=moved(w.y1_m, oy)) for w in plan.wings]


class StaleParts(Refused):
    """Номера частей в участках листа не сходятся с крыльями: лист собран другим разбиением."""

    def __init__(self, detail: str):
        super().__init__(Refusal.SHEET_PARTS_STALE, detail)


def _show(runs: list[tuple[int, float, float]]) -> list[tuple[int, float, float]]:
    return [(part, round(x0, 2), round(x1, 2)) for part, x0, x1 in runs]


def parts_of(sheet: FacadeSheet, corners: list[Point]) -> list[Rect]:
    """Крылья листа. Хранимые `sheet.wings` — как есть; у листа без них (собран до того,
    как лист стал их хранить) — разбиение контура, но только если участки сторон на нём ложатся:
    те же номера и границы. Иначе отказ `StaleParts`, а не чужая крыша под чужими номерами."""
    if sheet.wings:
        return sheet.wings
    rects = wings(corners)
    for k, f in enumerate(sheet.facades if stepped(sheet) else []):  # без участков сверять нечего
        length = f.side.length_m
        want = sorted((part, length - t1, length - t0) for part, t0, t1 in edge_runs(
            corners[k], corners[(k + 1) % len(corners)], rects))
        have = sorted((r.part, r.x0_m, r.x1_m) for r in f.runs)
        if len(want) != len(have) or any(
                a[0] != b[0] or abs(a[1] - b[1]) > EPS or abs(a[2] - b[2]) > EPS
                for a, b in zip(want, have, strict=True)):
            raise StaleParts(f"сторона {k}: у листа участки по частям {_show(have)}, а крылья "
                             f"контура сегодня дают {_show(want)}")
    return rects


# ——— Шаг 4: участки как отдельные стены ———


class Piece(NamedTuple):
    """Участок стены: сторона k, его номер j в стороне."""

    k: int
    j: int
    run: WallRun


def pieces(sheet: FacadeSheet) -> list[Piece]:
    return [Piece(k, j, r) for k, f in enumerate(sheet.facades) for j, r in enumerate(f.runs)]


def run_spec(spec: HouseSpec, floors: int) -> HouseSpec:
    """Параметры части в `floors` этажей. Крыша плоская: скаты над участком не строятся, а на
    стороне без смысла контура roof.py спотыкался бы о незамкнутый обход."""
    flat = Roof(kind=RoofKind.FLAT, material=spec.roof.material)
    return spec.model_copy(update={
        "floors": floors, "floor_heights_m": spec.floor_heights_m[:floors], "roof": flat,
        "eaves_m": level(spec, floors).eaves_m, "wing_floors": None})


def sub_sheets(sheet: FacadeSheet) -> dict[int, tuple[FacadeSheet, list[Piece]]]:
    """Для каждой этажности частей — «дом» из её участков (стены подряд) и сами участки."""
    groups: dict[int, list[Piece]] = {}
    for p in pieces(sheet):
        groups.setdefault(p.run.floors, []).append(p)
    return {floors: (unfold(FacadeSheet(
        spec=run_spec(sheet.spec, floors),
        facades=[SideFacade(side=_run_side(sheet.facades[p.k].side, p.run,
                                           sheet.facades[p.k].runs, n))
                 for n, p in enumerate(items)])), items)
        for floors, items in groups.items()}


def _run_side(side: Side, run: WallRun, runs: list[WallRun], index: int) -> Side:
    """Сторона длиной с участок: проёмы и запретные зоны — внутри участка, x от его края; проём
    на границе частей — у части с большей долей (`home_run`), отрезанный по участку."""
    inside = [c for c in (clamped(o, runs) for o in side.openings) if c.x_m >= run.x0_m - EPS
              and c.x_m + c.width_m <= run.x1_m + EPS and home_run(c, runs) == run]
    forbidden = [z.model_copy(update={"x0_m": max(z.x0_m, run.x0_m) - run.x0_m,
                                      "x1_m": min(z.x1_m, run.x1_m) - run.x0_m})
                 for z in side.forbidden if min(z.x1_m, run.x1_m) - max(z.x0_m, run.x0_m) > EPS]
    return side.model_copy(update={
        "index": index, "length_m": run.x1_m - run.x0_m, "forbidden": forbidden,
        "openings": [o.model_copy(update={"x_m": o.x_m - run.x0_m}) for o in inside],
        "has_entrance": any(o.kind is OpeningKind.ENTRANCE for o in inside)})


def merge(sheet: FacadeSheet, answers: dict[int, FacadeSheet],
          items: dict[int, list[Piece]]) -> FacadeSheet:
    """Ответы по частям (этажность → «дом» из участков) — на стены дома: элементы и зоны участков
    сдвинуты на его x0; если участков у стороны несколько, id элементов получают номер участка.
    Акцентные зоны крыльев согласуются с главным корпусом."""
    elements: dict[int, list[Element]] = {}
    zones: dict[int, list[MaterialZone]] = {}
    for floors, pcs in items.items():
        for n, p in enumerate(pcs):
            wall = answers[floors].facades[n]
            many = len(sheet.facades[p.k].runs) > 1
            elements.setdefault(p.k, []).extend(_moved(e, p, many) for e in wall.elements)
            zones.setdefault(p.k, []).extend(_shifted_zone(z, p.run.x0_m) for z in wall.zones)
    facades = [f.model_copy(update={"elements": sorted(elements.get(k, []), key=_order),
                                    "zones": zones.get(k, [])})
               for k, f in enumerate(sheet.facades)]
    return _harmonize_part_zones(sheet.model_copy(update={"facades": facades}), answers, items)


def _wainscot_band(sheet: FacadeSheet, sub: FacadeSheet) -> tuple[float, float, str] | None:
    """Если на стенах корпуса есть нижний горизонтальный пояс `ACCENT` (`wainscot`),
    вернуть его `(y0, y1, material)`; материал — самый частый среди совпавших поясов,
    при равенстве — лексикографически меньший; иначе None."""
    low = sheet.spec.plinth_m
    first_top = low + (sheet.spec.floor_heights_m[0] if sheet.spec.floor_heights_m else 2.75)
    bands: list[tuple[float, float, str]] = []
    for f in sub.facades:
        for z in f.zones:
            if z.role is not ZoneRole.ACCENT:
                continue
            xs = [x for x, _ in z.shape]
            ys = [y for _, y in z.shape]
            if (max(xs) - min(xs) >= 0.7 * f.side.length_m
                    and min(ys) <= low + 0.15 and max(ys) <= first_top * 0.85):
                bands.append((min(ys), max(ys), z.material))
    if not bands:
        return None
    y0 = sorted(b[0] for b in bands)[len(bands) // 2]
    y1 = sorted(b[1] for b in bands)[len(bands) // 2]
    materials = [b[2] for b in bands]
    material = sorted(set(materials), key=lambda m: (-materials.count(m), m))[0]
    return y0, y1, material


def _sync_side_zones(f: SideFacade, w_runs: list[WallRun],
                     main_band: tuple[float, float, str] | None) -> SideFacade:
    if not w_runs:
        return f
    kept = [z for z in f.zones if z.role is not ZoneRole.ACCENT or not _in_runs(z, w_runs)]
    if main_band is not None:
        y0, y1, material = main_band
        for r in w_runs:
            top = min(y1, r.eaves_m - 0.5)
            if top > y0 + EPS:
                kept.append(MaterialZone.rect(
                    ZoneRole.ACCENT, material, (r.x0_m, y0, r.x1_m, top)))
    return f.model_copy(update={"zones": kept})


def _harmonize_part_zones(sheet: FacadeSheet, answers: dict[int, FacadeSheet],
                          items: dict[int, list[Piece]]) -> FacadeSheet:
    """Согласовать акцентные зоны низких крыльев с главным корпусом (`floors == spec.floors`)."""
    main_floors = sheet.spec.floors
    if main_floors not in answers or len(answers) < 2:
        return sheet
    main_sub = answers[main_floors]
    main_has_accent = any(z.role is ZoneRole.ACCENT for f in main_sub.facades for z in f.zones)
    main_band = _wainscot_band(sheet, main_sub)
    if main_has_accent and main_band is None:
        return sheet
    wing_runs: dict[int, list[WallRun]] = {}
    for floors, pcs in items.items():
        if floors != main_floors:
            for p in pcs:
                wing_runs.setdefault(p.k, []).append(p.run)
    facades = [_sync_side_zones(f, wing_runs.get(k, []), main_band)
               for k, f in enumerate(sheet.facades)]
    return sheet.model_copy(update={"facades": facades})


def _in_runs(z: MaterialZone, runs: list[WallRun]) -> bool:
    xs = [x for x, _ in z.shape]
    mid = (min(xs) + max(xs)) / 2
    return any(r.x0_m - EPS <= mid <= r.x1_m + EPS for r in runs)


def _order(e: Element) -> tuple[float, str]:
    return e.x_m, e.id


def _moved(e: Element, p: Piece, many: bool) -> Element:
    prefix = f"r{p.j}_" if many else ""
    return e.model_copy(update={
        "id": prefix + e.id, "x_m": e.x_m + p.run.x0_m,
        "parent": prefix + e.parent if e.parent else None})


def _shifted_zone(z: MaterialZone, dx: float) -> MaterialZone:
    return z.model_copy(update={"shape": [(x + dx, y) for x, y in z.shape]})


PART_SEP = "#p"


def _split_elements(elements: list[Element], run: WallRun, runs: list[WallRun]) -> list[Element]:
    length = run.x1_m - run.x0_m
    mine = [e for e in elements if _span_run(e.x_m, e.x_m + e.w_m, runs) == run]
    kept = {e.id for e in mine}
    out = []
    for e in mine:
        x0 = max(0.0, min(length, round(e.x_m - run.x0_m, 3)))
        x1 = max(x0, min(length, round(e.x_m + e.w_m - run.x0_m, 3)))
        out.append(e.model_copy(update={
            "x_m": x0, "w_m": round(x1 - x0, 3),
            "parent": e.parent if e.parent in kept else None,
        }))
    return out


def _split_zones(zones: list[MaterialZone], run: WallRun) -> list[MaterialZone]:
    length = run.x1_m - run.x0_m
    out = []
    for z in zones:
        xs = [x for x, _ in z.shape]
        if max(xs) <= run.x0_m + EPS or min(xs) >= run.x1_m - EPS:
            continue
        pts = [(max(0.0, min(length, round(x - run.x0_m, 3))), y) for x, y in z.shape]
        out.append(z.model_copy(update={"shape": pts}))
    return out


def split(sheet: FacadeSheet) -> dict[int, FacadeSheet]:
    """Разбить заполненный ступенчатый лист по группам этажностей (`sub_sheets`), сохранив
    элементы и зоны отделки внутри каждого участка; дом без ступеней — одна запись."""
    if not stepped(sheet):
        return {sheet.spec.floors: sheet}
    out: dict[int, FacadeSheet] = {}
    for floors, (sub, pcs) in sub_sheets(sheet).items():
        walls = []
        for wall, p in zip(sub.facades, pcs, strict=True):
            src = sheet.facades[p.k]
            walls.append(wall.model_copy(update={
                "elements": _split_elements(src.elements, p.run, src.runs),
                "zones": _split_zones(src.zones, p.run),
            }))
        out[floors] = sub.model_copy(update={"facades": walls})
    return out


def records(name: str, sheet: FacadeSheet) -> list[tuple[str, FacadeSheet]]:
    """Записи корпуса для дома: одна для дома одной высоты, по одной на группу этажностей —
    для ступенчатого дома (gf#466)."""
    if not stepped(sheet):
        return [(name, sheet)]
    return [(f"{name}{PART_SEP}{floors}", part) for floors, part in split(sheet).items()]


def house_of(record_name: str) -> str:
    """Имя дома по ключу записи корпуса (`rect-000001#p2` → `rect-000001`)."""
    return record_name.partition(PART_SEP)[0]


def unit_of(record_name: str, sheet: FacadeSheet) -> FacadeSheet:
    """Лист части по ключу записи корпуса (`rect-000001#p2` → 2-этажная группа дома)."""
    if PART_SEP not in record_name:
        return sheet
    floors = int(record_name.partition(PART_SEP)[2])
    return split(sheet)[floors]


def slabs(sheet: FacadeSheet, corners: list[Point]) -> list[tuple[Polygon, float]]:
    """Плоская кровля дома объёмом (gf#322): плита над каждой частью на её
    карнизе. Крылья — из листа (`parts_of`), в координатах углов дома."""
    eaves = {r.part: r.eaves_m for f in sheet.facades for r in f.runs}
    return [([(w.x0_m, w.y0_m), (w.x1_m, w.y0_m), (w.x1_m, w.y1_m), (w.x0_m, w.y1_m)], eaves[k])
            for k, w in enumerate(parts_of(sheet, corners))]


class StepWall(NamedTuple):
    """Вертикальная стена перепада высот на стыке частей ступенчатого дома (gf#562, gf#567)."""

    a: Point
    b: Point
    z_low: float
    z_high: float
    normal: Point  # наружная нормаль стены перепада: от высокой части в сторону низкой


def step_wall_segments(part_slabs: list[tuple[Polygon, float]]) -> list[StepWall]:
    """Общие рёбра частей разной высоты ступенчатого дома с плоской крышей: отрезок `a→b`,
    высоты `z_low..z_high` и наружная нормаль (в сторону низкой части)."""
    polys = [(shapely.Polygon(shape), h) for shape, h in part_slabs]
    out: list[StepWall] = []
    for i, (poly_a, h_a) in enumerate(polys):
        for poly_b, h_b in polys[i + 1:]:
            if abs(h_a - h_b) <= EPS:
                continue
            low_poly, z_low, z_high = (poly_a, h_a, h_b) if h_a < h_b else (poly_b, h_b, h_a)
            shared = poly_a.boundary.intersection(poly_b.boundary)
            parts_geom = shared.geoms if hasattr(shared, "geoms") else (shared,)
            for seg in parts_geom:
                if not isinstance(seg, shapely.LineString) or seg.length <= EPS:
                    continue
                (x0, y0), (x1, y1) = seg.coords[0], seg.coords[-1]
                nx, ny = -(y1 - y0) / seg.length, (x1 - x0) / seg.length
                mx, my = (x0 + x1) / 2, (y0 + y1) / 2
                probe = min(0.05, seg.length / 4)
                if not low_poly.covers(shapely.Point(mx + nx * probe, my + ny * probe)):
                    nx, ny = -nx, -ny
                out.append(StepWall((x0, y0), (x1, y1), z_low, z_high, (nx, ny)))
    return out


def step_walls(part_slabs: list[tuple[Polygon, float]]) -> list[list[tuple[float, float, float]]]:
    """Вертикальные закрывающие стены перепада высот (3D-четырёхугольники) для 3D и 2D."""
    return [[(w.a[0], w.a[1], w.z_low), (w.b[0], w.b[1], w.z_low),
             (w.b[0], w.b[1], w.z_high), (w.a[0], w.a[1], w.z_high)]
            for w in step_wall_segments(part_slabs)]
