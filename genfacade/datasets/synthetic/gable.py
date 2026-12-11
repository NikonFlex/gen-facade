"""Окна во фронтоне синтетики (gf#321, `data: Синтетика своим генератором`).

У дома с двускатной крышей с долей `[facade.gable] share` на каждой щипцовой стене — от нуля до
трёх окон этажа под скатом: окно — одного из типоразмеров окон этажей дома (у дома их не больше,
чем допускает свод, — запись токенами не меняет размеров), низ — от карниза на `sill_m`, на оси
конька, а два и три — симметрично с простенком `openings.between_m`; рамка — в стене с отступом
`checks.slope_offset_m` от ската, как держат страж и валидатор. Не влезает — окон меньше, ни одно —
стена без окон; глухая стена глухая и во фронтоне; стена с окнами — без карниза (щипцовая).
Свой поток случайных чисел: при доле ноль дома прежние байт в байт.
"""

import random
from collections.abc import Callable, Iterator

import shapely

from genfacade import derive, roof, window_shape
from genfacade.config import Config
from genfacade.datasets.synthetic.plan import on_grid
from genfacade.schema import (
    EPS,
    Element,
    ElementClass,
    FacadeSheet,
    HouseSpec,
    OpeningVariant,
    Polygon,
    RoofKind,
    Trim,
    VariantKind,
)
from genfacade.train import tokens

# Сдвиги ряда окон в шагах сетки, по порядку: ось конька, рядом. Протокол поиска места, а не
# настройка: двух шагов в каждую сторону хватает, чтобы уйти от почти совпавшей оси окна этажа.
AXIS_SHIFTS = (0, 1, -1, 2, -2)


def windows(rng: random.Random, sheet: FacadeSheet, cfg: Config) -> list[list[Element]]:
    """Окна во фронтоне каждой стены листа (у стены без фронтона — пусто); sheet — стены с
    окнами этажей."""
    rules, spec = cfg.synthetic.facade.gable, sheet.spec
    none: list[list[Element]] = [[] for _ in sheet.facades]
    if rules.share <= 0 or spec.roof.kind is not RoofKind.GABLE or rng.random() >= rules.share:
        return none
    templates = _templates(sheet, cfg)
    out = []
    for k, (f, above) in enumerate(zip(sheet.facades, roof.gables(sheet), strict=True)):
        blind = not any(e.cls is ElementClass.WINDOW for e in f.elements)  # глухая на всех этажах
        if above is None or not templates or blind:
            out.append([])
            continue
        count = rng.choices(range(len(rules.count_weights)), rules.count_weights)[0]
        y = round(spec.eaves_m + on_grid(rng, rules.sill_m, cfg.synthetic.spec.grid_m), 3)
        room = roof.room(f.side.length_m, spec.eaves_m, above, cfg.checks.slope_offset_m)
        apex = max(above, key=lambda p: p[1])[0]
        axes = [w.x_m + w.w_m / 2 for w in f.elements if w.cls is ElementClass.WINDOW]
        top = max(p[1] for p in above)
        out.append(_fit(rng, k, count, (apex, y), templates, (room, axes, top), spec.floors + 1,
                        cfg, _shuttered(spec, f.side.length_m, above, cfg)))
    return out


Shuttered = Callable[[Element, list[float], float], bool]


def _shuttered(spec: HouseSpec, length: float, above: Polygon,
               cfg: Config) -> Shuttered | None:
    """Проверка ряда окон: у каждого пара ставен (и наличник, как у окна этажа) целиком в силуэте
    стены с фронтоном (gf#373); у дома без ставен проверки нет."""
    if not spec.trim.has(Trim.SHUTTERS):
        return None
    shape = roof.wall_shape(length, spec.eaves_m, above).buffer(EPS, join_style="mitre")
    marks = {Trim.SILL, Trim.CASING, Trim.SHUTTERS}
    wall = derive.Wall(spec, length, cfg.derive)

    def fits(t: Element, xs: list[float], y: float) -> bool:
        windows = [t.model_copy(update={"id": f"w{i}", "x_m": x, "y_m": y})
                   for i, x in enumerate(xs)]
        return all(shape.contains(shapely.box(b.x_m, b.y_m, b.x_m + b.w_m, b.y_m + b.h_m))
                   for w in windows for b in derive.shutters_of(w, {w.id: marks}, wall))
    return fits


def _templates(sheet: FacadeSheet, cfg: Config) -> list[Element]:
    """Окна этажей дома разных размеров, от меньшего: окно во фронтоне — как одно из них (не
    панорамное — у него нет пола). Пока у дома типоразмеров меньше, чем допускает свод, — ещё и
    низкое окно ширины самого узкого (`windows.narrow_heights_m`): окна во фронтоне у настоящих
    домов ниже окон этажа (0,6–1,5 м против 1,3–1,8, docs/tasks/gf-0321.md)."""
    found: dict[tuple[float, float], Element] = {}
    every = {(w.w_m, w.h_m) for f in sheet.facades for w in f.elements
             if w.cls is ElementClass.WINDOW}
    for f in sheet.facades:
        for w in f.elements:
            panoramic = w.variant is not None and w.variant.kind is VariantKind.PANORAMIC
            if w.cls is ElementClass.WINDOW and not panoramic:
                found.setdefault((w.w_m, w.h_m), w)
    if found and len(every) < tokens.window_types(cfg):
        narrow = found[min(found)]
        for h in cfg.synthetic.facade.windows.narrow_heights_m:
            found.setdefault((narrow.w_m, h), narrow.model_copy(update={"h_m": h}))
            break  # одна высота: типоразмер на дом — один лишний
    return [found[s] for s in sorted(found, key=lambda s: (s[0] * s[1], s))]


def _fit(rng: random.Random, k: int, count: int, at: tuple[float, float],
         templates: list[Element], wall: tuple[shapely.Geometry, list[float], float], floor: int,
         cfg: Config, shuttered: Shuttered | None = None) -> list[Element]:
    """Больше всего окон, не больше count, случайного из размеров, что влезают во фронтон; at —
    ось конька и низ окна; wall — место во фронтоне и оси окон этажей стены. Края — на сетке
    синтетики, как у всех проёмов; ряд сдвигается на шаг, если ось окна почти (но не точно)
    совпала с осью окна этажа — валидатор предупредил бы (`axis_align`). Окно вида `slope` (gf#319)
    ставится рамкой через скат (`_crossing`); не нашлось места — окно как у этажа. У дома со
    ставнями (`shuttered`) из рядов берутся те, где ставни не выходят за скат, если такие есть:
    у настоящих домов со ставнями они у каждого окна выше карниза (gf#373)."""
    (apex, y), (room, axes, top) = at, wall
    for n in range(count, 0, -1):
        rows = []
        for t in templates:
            for xs in _shifted(n, apex, t, cfg):
                if all(room.contains(_box((x, y, t.w_m, t.h_m))) for x in xs) and not _clash(
                        xs, t, axes, cfg):
                    rows.append((t, xs))
                    break
        if rows:
            if shuttered is not None:
                rows = [r for r in rows if shuttered(r[0], r[1], y)] or rows
            t, xs = rng.choice(rows)
            variant = _shaped(rng, t.variant, cfg)
            if variant is not None and variant.kind is VariantKind.SLOPE:
                across = _crossing(n, (apex, y, top), templates, (room, axes), cfg)
                if across:
                    t, xs = rng.choice(across)
                else:
                    variant = t.variant
            return [Element(
                id=f"g{k}_{i + 1}", cls=ElementClass.WINDOW, x_m=x, y_m=y,
                w_m=t.w_m, h_m=t.h_m, floor=floor,
                variant=(t.variant if variant is not None and variant.kind is VariantKind.SLOPE
                         and room.contains(_box((x, y, t.w_m, t.h_m))) else variant))
                for i, x in enumerate(xs)]
    return []


Row = tuple[Element, list[float]]


def _crossing(n: int, at: tuple[float, float, float], templates: list[Element],
              wall: tuple[shapely.Geometry, list[float]], cfg: Config) -> list[Row]:
    """Ряды из n окон `slope` (gf#319): рамка хотя бы у одного окна выходит за скат, а контур — не
    меньше `checks.slope_share` рамки (как держат страж и валидатор); верх рамки — не выше конька
    `top`. Края и оси — как у окон в стене (`_fit`)."""
    (apex, y, top), (room, axes) = at, wall
    share = cfg.checks.slope_share
    rows = []
    for t in templates:
        if y + t.h_m > top:
            continue
        for xs in _shifted(n, apex, t, cfg):
            reach = all(window_shape.reach(room, x, y, t.w_m, t.h_m) >= share for x in xs)
            crossing = any(not room.contains(_box((x, y, t.w_m, t.h_m))) for x in xs)
            if reach and crossing and not _clash(xs, t, axes, cfg):
                rows.append((t, xs))
                break
    return rows


def _shifted(n: int, apex: float, t: Element, cfg: Config) -> Iterator[list[float]]:
    """Левые края n окон ряда на сетке синтетики, по сдвигам `AXIS_SHIFTS` от оси конька."""
    grid, gap = cfg.synthetic.spec.grid_m, cfg.synthetic.openings.between_m
    base = [round(round(x / grid) * grid, 3) for x in _row(n, apex, t.w_m, gap)]
    for shift in AXIS_SHIFTS:
        yield [round(x + shift * grid, 3) for x in base]


def _clash(xs: list[float], t: Element, axes: list[float], cfg: Config) -> bool:
    """Ось окна почти (но не точно) совпала с осью окна этажа — валидатор предупредил бы
    (`axis_align`); запас в шаг: окна этажа сетка сдвигает."""
    return any(cfg.checks.eps_m < abs(x + t.w_m / 2 - a) <= cfg.checks.align_m
              + cfg.synthetic.spec.grid_m for x in xs for a in axes)


def _shaped(rng: random.Random, variant: OpeningVariant | None,
            cfg: Config) -> OpeningVariant | None:
    """Вид окна во фронтоне по форме (gf#319): как у окна этажа или арка, круг — по весам."""
    shapes = cfg.synthetic.facade.gable.shapes
    if not shapes:
        return variant
    kind = rng.choices(list(shapes), list(shapes.values()))[0]
    if kind is VariantKind.REGULAR:
        return variant
    base = variant or OpeningVariant()
    return base.model_copy(update={"kind": kind})


def _row(n: int, apex: float, w: float, gap: float) -> list[float]:
    """Левые края n окон шириной w, симметрично оси конька, с простенком gap."""
    span = n * w + (n - 1) * gap
    return [apex - span / 2 + i * (w + gap) for i in range(n)]


def _box(b: tuple[float, float, float, float]) -> shapely.Polygon:
    x, y, w, h = b
    return shapely.box(x + EPS, y + EPS, x + w - EPS, y + h - EPS)
