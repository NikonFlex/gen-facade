"""Шаг 5: окна, двери, карниз и цоколь — на отметки параметров дома (gf#272, gf#275, gf#313,
`facade: Высоты цоколя и карниза — из параметров`, `facade: Нуль отметок — земля`).

Параметры дома одни на все стены, а модель шага 4 ставит эти уровни на каждой стене по-своему:
карниз куском посреди стены и ниже отметки карниза, цоколь на одной стене из четырёх и выше
отметки цоколя, дверь на 1,85 м при поле 0,76 (листы проверки gf#268). Поэтому их ставит код:
- дверь — низ на полу своего этажа (`floor_levels`), высота та же, но с козырьком не выше
  отметки карниза; двери этажа с разбросом высот больше `door_spread_m` — все на медиану (gf#313:
  у настоящих домов они в пределах 0,12 м, модель ставит разные); козырёк едет с ней (follow.py)
  и пропадает, если налез на чужой проём, как в derive.py; крыльцо — от земли до её низа.
  Гаражные ворота стоят на земле, их не трогаем;
- крыльцо — у двери первого этажа, чей низ выше земли больше `porch_min_m` (gf#276): площадка от
  земли до низа двери, шире двери на `porch_pad_m`, материал цоколя. Крыльцо модели у двери не
  дублируется, а встаёт на те же отметки; у двери на земле крыльца нет;
- карниз — во всю стену, верх на `eaves_m`, высота — как у карниза модели на этой стене (у
  нескольких кусков — медиана), низ не ниже верха проёмов; стене без карниза он не добавляется —
  у настоящих домов карниз бывает только на части стен; на стене без края ската (щипцовая,
  высокая стена односкатной крыши, `roof.eave_walls`) карниза нет — у настоящих домов теста его
  там нет (gf#320, хозяин 07.11: «карниз выпирает за крышу»);
- цоколь — если он у дома есть (`plinth_m > 0` и модель поставила его хоть на одной стене) — на
  всех стенах от земли до `plinth_m`, материал — самый частый у цоколя модели. У 9 из 27 настоящих
  домов реального теста `plinth_m > 0` (пол поднят), а зоны цоколя нет — её не добавляем, если
  модель её не ставила. Зона «цоколь» модели до самого карниза — основная отделка, а не цоколь;
- окно во фронтоне (этажа под скатом, gf#321) стоит где стоит: у него нет пола и линии этажа;
- окно — низ не ниже пола своего этажа (не в цоколе); верх, отскочивший от общей линии этажа
  дальше `window_jump_m`, — на линию (gf#275). Линия — медиана верха окон этажа на всех стенах
  дома: окна разных стен видны вместе на углу и в 3D, а настоящие дома держат их на одной высоте с
  разбросом в сантиметры. Окно в пол линии не держит; подоконник, наличник, ставни — за окном;
- дверь уже `door_min_w_m` расширяется, проём ближе `corner_min_m` к углу отодвигается от него —
  если место свободно; проём плана (`fixed`) не трогается, ребёнок едет за проёмом (gf#313);
- остальные зоны модели упираются в края окон, дверей, карниза и цоколя (`validate._anchored`):
  эти края едут на новые отметки вместе с ними, а что ниже верха цоколя — поднимается до него.
"""

from collections import Counter
from statistics import median
from typing import NamedTuple

from genfacade import parts, roof
from genfacade.config import Checks
from genfacade.config.styles_cfg import LIGHT_FINISH_KINDS
from genfacade.derive import TRIM_OF, hits
from genfacade.follow import box, follow
from genfacade.schema import (
    DOOR_KINDS,
    EPS,
    OPENINGS,
    Element,
    ElementClass,
    FacadeSheet,
    HouseSpec,
    MaterialZone,
    PaletteRole,
    Polygon,
    SideFacade,
    VariantKind,
    WallRun,
    ZoneRole,
)

Move = tuple[float, float]  # прежняя отметка края → новая
DoorGroup = tuple[int, bool]  # этаж и «с фрамугой»: дверь с фрамугой выше, это не разброс


class House(NamedTuple):
    """Общее для всех стен дома."""

    spec: HouseSpec
    plinth: str | None  # материал цоколя; None — цоколя у дома нет
    heads: dict[int, float]  # этаж → общая линия верха окон по дому
    eaves: set[int]  # стены с карнизом — под краем ската
    cfg: Checks
    doors: dict[DoorGroup, float]  # группы дверей с разбросом высот → общая высота


def levels(sheet: FacadeSheet, cfg: Checks) -> FacadeSheet:
    house = _house(sheet, cfg)
    return sheet.model_copy(update={"facades": [_wall(k, f, house)
                                                for k, f in enumerate(sheet.facades)]})


def _house(sheet: FacadeSheet, cfg: Checks) -> House:
    return House(sheet.spec, _plinth_material(sheet, cfg), _heads(sheet), roof.eave_walls(sheet),
                 cfg, _door_heights(sheet, cfg))


def run_levels(sheet: FacadeSheet, cfg: Checks) -> FacadeSheet:
    """Собранный лист ступенчатого дома (gf#678): карниз и верх зон — по фактическому карнизу
    участка (`WallRun.eaves_m`), без повторной привязки проёмов."""
    if not any(f.runs for f in sheet.facades):
        return sheet
    house = _house(sheet, cfg)
    return sheet.model_copy(update={"facades": [
        _run_wall(f, house) if f.runs else f for f in sheet.facades]})


def _run_wall(f: SideFacade, house: House) -> SideFacade:
    after = _cornice(f, house)
    zones = []
    for z in f.zones:
        xs = [x for x, _ in z.shape]
        mid = (min(xs) + max(xs)) / 2
        run = next((r for r in f.runs if r.x0_m <= mid < r.x1_m), None)
        if run is None:
            zones.append(z)
            continue
        moves = _run_moves(f, after, run)
        if z.role is ZoneRole.MAIN:
            moves.append((parts.level(house.spec, run.floors).eaves_m, run.eaves_m))
        if (kept := _run_zone(z, moves, run.eaves_m, house.cfg)) is not None:
            zones.append(kept)
    return after.model_copy(update={"zones": zones})


def _run_moves(before: SideFacade, after: SideFacade, run: WallRun) -> list[Move]:
    """Движение краёв карниза только своего участка."""
    def inside(f: SideFacade) -> list[Element]:
        return [c for c in _cornices(f) if run.x0_m <= c.x_m + c.w_m / 2 < run.x1_m]

    return [(a, b) for c in inside(before) for one in inside(after)
            for a, b in zip(_edges(c), _edges(one), strict=True)
            if abs(a - b) > EPS and EPS < a]


def _run_zone(z: MaterialZone, moves: list[Move], ceiling: float,
              cfg: Checks) -> MaterialZone | None:
    """Верх зоны участка — по его карнизу: выше `ceiling` срезан; сжатая в полосу зона пропадает."""
    shape = [(x, min(_moved_y(y, moves, cfg.eps_m), ceiling)) for x, y in z.shape]
    return _reshaped(z, shape, cfg)


def _reshaped(z: MaterialZone, shape: Polygon, cfg: Checks) -> MaterialZone | None:
    if max(y for _, y in shape) - min(y for _, y in shape) <= cfg.eps_m:
        return None
    return z.model_copy(update={"shape": shape})


def _wall(k: int, f: SideFacade, house: House) -> SideFacade:
    if k not in house.eaves:
        f = f.model_copy(update={"elements": [e for e in f.elements
                                              if e.cls is not ElementClass.CORNICE]})
    leveled = _porches(_cornice(_fitted(_doors(_windows(f, house), house), house), house), house)
    return _zones(leveled, _moves(f, leveled, house.spec), house)


def _ys(z: MaterialZone) -> list[float]:
    return [y for _, y in z.shape]


def _low(z: MaterialZone, spec: HouseSpec, cfg: Checks) -> bool:
    """Цоколь модели — зона роли «цоколь», которая не доходит до карниза."""
    return z.role is ZoneRole.PLINTH and max(_ys(z)) < spec.eaves_m - cfg.eps_m


def _plinth_material(sheet: FacadeSheet, cfg: Checks) -> str | None:
    """Материал цоколя дома — самый частый у цоколя модели; цоколя у дома нет — None."""
    if sheet.spec.plinth_m <= EPS:
        return None
    found = Counter(z.material for f in sheet.facades for z in f.zones if _low(z, sheet.spec, cfg))
    return found.most_common(1)[0][0] if found else None


def _floor(e: Element, spec: HouseSpec) -> int:
    return min(e.floor or 1, spec.floors)


def _floor_y(d: Element, spec: HouseSpec) -> float:
    return spec.floor_levels()[_floor(d, spec) - 1]


def _in_floor(w: Element) -> bool:
    """Окно в пол: линии верха этажа не держит, его низ — пол."""
    return w.variant is not None and w.variant.kind is VariantKind.PANORAMIC


def _heads(sheet: FacadeSheet) -> dict[int, float]:
    """Общая линия верха окон этажа — медиана верха окон этажа на всех стенах, кроме окон в пол
    и во фронтоне."""
    tops: dict[int, list[float]] = {}
    for f in sheet.facades:
        for w in f.elements:
            roofed = roof.under_roof(w, sheet.spec.floors)
            if w.cls is ElementClass.WINDOW and not _in_floor(w) and not roofed:
                tops.setdefault(_floor(w, sheet.spec), []).append(w.y_m + w.h_m)
    return {n: median(ys) for n, ys in tops.items()}


def _windows(f: SideFacade, house: House) -> SideFacade:
    """Окна — не ниже пола этажа и на линии верха этажа, их дети — за ними. Окно, которое на новом
    месте налезло бы на другой проём, остаётся где было: брак сдвига хуже неровной линии."""
    moved = {w.id: m for w in f.elements
             if w.cls is ElementClass.WINDOW and not roof.under_roof(w, house.spec.floors)
             and (m := _window(w, house)) is not None
             and not any(hits(m, o) for o in f.elements if o.cls in OPENINGS and o.id != w.id)}
    return _shifted(f, moved)


def _window(w: Element, house: House) -> Element | None:
    """Окно на отметках этажа или None, если оно на них и стоит. Вверх из цоколя оно едет целиком;
    к линии верха — тоже целиком, но не ниже пола, тогда низ остаётся на полу."""
    spec, cfg = house.spec, house.cfg
    floor = _floor_y(w, spec)
    y, h = max(w.y_m, floor), w.h_m
    line = house.heads.get(_floor(w, spec))
    if (line is not None and not _in_floor(w) and abs(y + h - line) > cfg.window_jump_m
            and line - floor > cfg.eps_m):
        y = max(line - h, floor)
        h = line - y
    if abs(y - w.y_m) <= cfg.eps_m and abs(h - w.h_m) <= cfg.eps_m:
        return None
    return w.model_copy(update={"y_m": y, "h_m": h})


def _shifted(f: SideFacade, moved: dict[str, Element]) -> SideFacade:
    """Сдвинутые проёмы на место, их дети — за ними; ребёнок, налезший на чужой проём, пропадает.
    Проём, записанный ребёнком другого проёма (брак разбора ответа), за ним не едет."""
    if not moved:
        return f
    out = [moved.get(e.id) or (e if e.cls in OPENINGS else _child(e, moved, f.elements))
           for e in f.elements]
    out = [e for e in out if e is not None]
    return f.model_copy(update={"elements": [e for e in out if not _blocked(e, moved, out)]})


def _group(d: Element, spec: HouseSpec) -> DoorGroup:
    return _floor(d, spec), d.variant is not None and d.variant.kind is VariantKind.TRANSOM


def _door_heights(sheet: FacadeSheet, cfg: Checks) -> dict[DoorGroup, float]:
    """Общая высота дверей этажа по дому — медиана, но только для групп, где двери расходятся
    больше `door_spread_m`: у настоящих домов они расходятся на сантиметры (gf#313)."""
    heights: dict[DoorGroup, list[float]] = {}
    for f in sheet.facades:
        for d in f.elements:
            if d.cls is ElementClass.DOOR:
                heights.setdefault(_group(d, sheet.spec), []).append(d.h_m)
    return {g: median(hs) for g, hs in heights.items() if max(hs) - min(hs) > cfg.door_spread_m}


def _doors(f: SideFacade, house: House) -> SideFacade:
    """Двери — на пол своего этажа и на общую высоту этажа, их дети — за ними."""
    moved = {d.id: _door(d, f, house) for d in f.elements if d.cls is ElementClass.DOOR
             and (abs(d.y_m - _floor_y(d, house.spec)) > house.cfg.eps_m
                  or abs(d.h_m - _height(d, house)) > house.cfg.eps_m)}
    return _shifted(f, moved)


def _height(d: Element, house: House) -> float:
    return house.doors.get(_group(d, house.spec), d.h_m)


def _door(d: Element, f: SideFacade, house: House) -> Element:
    """Дверь на полу этажа общей высоты этажа (нет общей — прежней); вместе с козырьком над ней —
    не выше пола следующего этажа и низа карниза стены, если он на ней есть."""
    spec, top = house.spec, d.y_m + d.h_m
    y, ceiling = _floor_y(d, spec), spec.floor_levels()[min(d.floor or 1, spec.floors)]
    if _cornices(f):
        ceiling = min(ceiling, spec.eaves_m - _cornice_h(_cornices(f)))
    over = max((c.y_m + c.h_m - top for c in f.elements
                if c.parent == d.id and c.y_m >= top - EPS), default=0.0)
    return d.model_copy(update={"y_m": y, "h_m": min(_height(d, house), ceiling - over - y)})


def _child(e: Element, moved: dict[str, Element], before: list[Element]) -> Element | None:
    """Крыльцо — за дверью по x и от земли до её низа (у двери на земле его нет), остальное — за
    дверью."""
    if e.cls is ElementClass.PORCH and e.parent in moved:
        y = moved[e.parent].y_m
        return _grounded(follow(e, moved, before), y) if y > EPS else None
    return follow(e, moved, before)


def _grounded(porch: Element, door_y: float) -> Element:
    """Крыльцо от земли до низа двери; стоит так — как было."""
    if abs(porch.y_m) <= EPS and abs(porch.h_m - door_y) <= EPS:
        return porch
    return porch.model_copy(update={"y_m": 0.0, "h_m": door_y})


def _fitted(f: SideFacade, house: House) -> SideFacade:
    """Дверь — не уже нормы, проём — не ближе нормы к углу (gf#313); проём плана не трогается."""
    return _cleared(_widened(f, house), house)


def _widened(f: SideFacade, house: House) -> SideFacade:
    """Дверь уже `door_min_w_m` — шире, вокруг середины; не вышло (налезет на проём или за стену) —
    вправо, затем влево; ни так — остаётся: места нет, брак сдвига хуже узкой двери."""
    cfg, length = house.cfg, f.side.length_m
    moved = {}
    for d in f.elements:
        if d.cls is ElementClass.DOOR and not d.fixed and d.w_m < cfg.door_min_w_m - cfg.eps_m:
            w = cfg.door_min_w_m
            for x in (d.x_m - (w - d.w_m) / 2, d.x_m, d.x_m + d.w_m - w):
                new = d.model_copy(update={"x_m": x, "w_m": w})
                if -EPS <= x and x + w <= length + EPS and not _on_opening(new, f.elements):
                    moved[d.id] = new
                    break
    return _shifted(f, moved)


def _on_opening(e: Element, elements: list[Element]) -> bool:
    return any(hits(e, o) for o in elements if o.cls in OPENINGS and o.id != e.id)


def _cleared(f: SideFacade, house: House) -> SideFacade:
    """Проём ближе `corner_min_m` к углу — от угла; соседи, на кого он налез, сдвигаются перед ним
    с прежним зазором. Не вышло (сосед из плана, не хватает стены) — проём остаётся."""
    length, gap = f.side.length_m, house.cfg.corner_min_m
    now = {e.id: e for e in f.elements if e.cls in OPENINGS}
    now = _flip(_from_corner(_flip(_from_corner(now, length, gap), length), length, gap), length)
    was = {e.id: e for e in f.elements}
    moved = {i: e for i, e in now.items()  # отражение даёт хвосты float — их за сдвиг не считаем
             if any(abs(a - b) > EPS for a, b in zip(box(e), box(was[i]), strict=True))}
    return _shifted(f, moved)


def _flip(items: dict[str, Element], length: float) -> dict[str, Element]:
    """Стена, отражённая по x: правый угол становится левым."""
    return {i: e.model_copy(update={"x_m": length - e.x_m - e.w_m}) for i, e in items.items()}


# Виды проёмов, что держат отступ от угла; угловое и ленточное окно стоит у угла по замыслу.
GAP_KINDS = (VariantKind.REGULAR, VariantKind.PANORAMIC, *DOOR_KINDS)


def _keeps_gap(e: Element) -> bool:
    return e.variant is None or e.variant.kind in GAP_KINDS


def _from_corner(items: dict[str, Element], length: float, gap: float) -> dict[str, Element]:
    """Каждый проём слева ближе `gap` к левому углу — на `gap`, если получается."""
    for e in sorted(items.values(), key=lambda e: e.x_m):
        cur = items[e.id]
        if not cur.fixed and _keeps_gap(cur) and cur.x_m < gap - EPS:
            items = _pushed(items, cur, gap, length - gap) or items
    return items


def _pushed(items: dict[str, Element], first: Element, x: float, limit: float
            ) -> dict[str, Element] | None:
    """Проём first — на x, а проёмы, на которые он налез, — вправо перед ним, с прежним зазором;
    None — если нужно сдвинуть проём плана или проём выходит за limit по правому краю."""
    out, queue = dict(items), [(first, x)]
    while queue:
        e, x = queue.pop(0)
        if (e.fixed and e is not first) or x + e.w_m > limit + EPS:
            return None
        before, new = out[e.id], out[e.id].model_copy(update={"x_m": x})
        out[e.id] = new
        queue += [(o, new.x_m + new.w_m + max(o.x_m - before.x_m - before.w_m, 0.0))
                  for o in out.values() if o.id != e.id and hits(new, o)]
    return out


def _porches(f: SideFacade, house: House) -> SideFacade:
    """Крыльцо у каждой двери первого этажа, чей низ выше земли больше `porch_min_m`: крыльцо
    модели у двери (по x, `parent` у разбора ответа бывает пустым или чужим) встаёт от земли до
    низа двери, а если его нет — ставится новое. Лишние крыльца без двери (например под окном)
    удаляются."""
    raised = [d for d in f.elements if d.cls is ElementClass.DOOR and (d.floor or 1) == 1
              and d.y_m > house.cfg.porch_min_m]
    fixed: dict[str, Element] = {}
    added = []
    for d in raised:
        mine = [p for p in f.elements if p.cls is ElementClass.PORCH and _across(p, d)]
        fixed |= {p.id: _grounded(p, d.y_m) for p in mine}
        if not mine and (new := _porch(d, f.side.length_m, house)) is not None:
            added.append(new)
    kept = [fixed[e.id] if e.id in fixed else e for e in f.elements
            if e.cls is not ElementClass.PORCH or e.id in fixed]
    if len(kept) == len(f.elements) and not fixed and not added:
        return f
    return f.model_copy(update={"elements": kept + added})


def _across(porch: Element, door: Element) -> bool:
    """Крыльцо стоит у двери: они пересекаются по x."""
    return min(porch.x_m + porch.w_m, door.x_m + door.w_m) - max(porch.x_m, door.x_m) > EPS


def _porch(d: Element, length_m: float, house: House) -> Element | None:
    """Новое крыльцо двери: шире двери на запас, но в пределах стены; дверь за краем стены
    (ответ недоученной модели, gf#217) — брак валидатора, крыльца у неё нет."""
    pad = house.cfg.porch_pad_m
    x0, x1 = max(0.0, d.x_m - pad), min(length_m, d.x_m + d.w_m + pad)
    if x1 - x0 <= EPS:
        return None
    return Element(id=f"p_{d.id}", cls=ElementClass.PORCH, x_m=x0, y_m=0.0, w_m=x1 - x0,
                   h_m=d.y_m, floor=1, parent=d.id, material=_porch_material(house))


def _porch_material(house: House) -> str | None:
    """Материал крыльца — цоколь дома: тот, что у зон цоколя, а если зон нет — роль «цоколь»
    палитры, а нет и её — материала нет (цвет по классу)."""
    if house.plinth is not None:
        return house.plinth
    has = any(m.id == PaletteRole.PLINTH for m in house.spec.materials)
    return PaletteRole.PLINTH if has else None


def _blocked(e: Element, moved: dict[str, Element], elements: list[Element]) -> bool:
    """Выводимый элемент сдвинутого проёма налез на чужой проём или его выводимый элемент —
    элементу без места его нет, как в derive.py (gf#242)."""
    if e.parent not in moved or e.cls not in TRIM_OF:
        return False
    return any(hits(e, o) for o in elements
               if (o.cls in OPENINGS or o.cls in TRIM_OF) and (o.parent or o.id) != e.parent)


def _cornices(f: SideFacade) -> list[Element]:
    return [e for e in f.elements if e.cls is ElementClass.CORNICE]


def _cornice_h(found: list[Element]) -> float:
    """Высота карниза стены — как у модели; у нескольких кусков — медиана."""
    return median(e.h_m for e in found)


def _cornice(f: SideFacade, house: House) -> SideFacade:
    """Карнизы стены — один во всю стену под отметкой карниза высотой модели, но не ниже верха
    проёмов и их выводимых элементов; места нет — карниза нет."""
    if not _cornices(f):
        return f
    if not f.runs:
        return _on_span(f, house, (0.0, f.side.length_m), house.spec.eaves_m)
    for run in f.runs:
        f = _on_span(f, house, (run.x0_m, run.x1_m), run.eaves_m)
    return f


def _on_span(f: SideFacade, house: House, span: tuple[float, float], eaves: float) -> SideFacade:
    """Объединять куски только внутри участка с общей высотой карниза."""
    x0, x1 = span
    eps = house.cfg.eps_m
    found = [e for e in _cornices(f) if x0 <= e.x_m + e.w_m / 2 < x1]
    if not found:
        return f
    below = [e.y_m + e.h_m for e in f.elements
             if (e.cls in OPENINGS or (e.cls in TRIM_OF and e.parent is not None))
             and e.x_m < x1 - EPS and e.x_m + e.w_m > x0 + EPS
             and not roof.under_roof(e, house.spec.floors)]
    h = min(_cornice_h(found), eaves - max(below, default=0.0))
    one = found[0].model_copy(update={"x_m": x0, "w_m": x1 - x0, "y_m": eaves - h,
                                      "h_m": h})
    if len(found) == 1 and all(abs(p - q) <= eps for p, q in zip(box(found[0]), box(one),
                                                                  strict=True)):
        return f  # уже на месте — хвосты float не трогают точные числа
    elements = [one if e is found[0] else e for e in f.elements
                if e not in found or (e is found[0] and h > eps)]
    return f.model_copy(update={"elements": elements})


def _edges(e: Element) -> Move:
    return e.y_m, e.y_m + e.h_m


def _moves(before: SideFacade, after: SideFacade, spec: HouseSpec) -> list[Move]:
    """Куда уехали низ и верх окон, дверей и карнизов стены; карнизы, слитые в один, — к нему.
    Земля и отметка карниза — края самой стены: они не двигаются, даже если на них стоял край
    проёма."""
    now = {e.id: e for e in after.elements}
    shifted = (ElementClass.WINDOW, ElementClass.DOOR)
    out = [(a, b) for d in before.elements if d.cls in shifted and d.id in now
           for a, b in zip(_edges(d), _edges(now[d.id]), strict=True)]
    out += [(a, b) for c in _cornices(before) for one in _cornices(after)
            if one.x_m <= c.x_m + c.w_m / 2 < one.x_m + one.w_m
            for a, b in zip(_edges(c), _edges(one), strict=True)]
    return [(a, b) for a, b in out if abs(a - b) > EPS and EPS < a < spec.eaves_m - EPS]


def _is_light_wainscot(z: MaterialZone, f: SideFacade, spec: HouseSpec) -> bool:
    """Нижняя горизонтальная юбка `ACCENT` у земли из лёгкой деревянной/сайдинговой отделки:
    архитектурно несовместима с цокольной зоной."""
    if z.role is not ZoneRole.ACCENT:
        return False
    accent_kind = next((m.kind for m in spec.materials if m.id == PaletteRole.ACCENT), "")
    if accent_kind not in LIGHT_FINISH_KINDS:
        return False
    xs = [x for x, _ in z.shape]
    ys = _ys(z)
    width = max(xs) - min(xs)
    first_top = spec.plinth_m + (spec.floor_heights_m[0] if spec.floor_heights_m else 2.75)
    return (width >= 0.7 * f.side.length_m
            and min(ys) <= spec.plinth_m + 0.15
            and max(ys) <= first_top * 0.85)


def _zones(f: SideFacade, moves: list[Move], house: House) -> SideFacade:
    """Цоколь стены — от земли до `plinth_m`; края остальных зон — за краями окон, дверей,
    карниза и цоколя модели. Нижняя деревянная юбка у земли отбрасывается."""
    spec, cfg = house.spec, house.cfg
    top = spec.plinth_m if house.plinth is not None else 0.0
    moves = [(max(_ys(z)), top) for z in f.zones if _low(z, spec, cfg)] + moves
    rest = [_lifted(z, moves, top, cfg) for z in f.zones
            if not _low(z, spec, cfg) and not _is_light_wainscot(z, f, spec)]
    base = ([MaterialZone.rect(ZoneRole.PLINTH, house.plinth, (0.0, 0.0, f.side.length_m, top))]
            if house.plinth is not None else [])
    return f.model_copy(update={"zones": base + [z for z in rest if z is not None]})


def _moved_y(y: float, moves: list[Move], eps: float) -> float:
    return next((b for a, b in moves if abs(y - a) <= eps), y)


def _lifted(z: MaterialZone, moves: list[Move], top: float, cfg: Checks) -> MaterialZone | None:
    """Точки зоны на прежнем краю — на новый, ниже верха цоколя — на верх. Зона, сжатая в
    полосу, пропадает. Зоны модели — прямоугольники (`constraints.ZONE_RECT`), так что сдвиг
    точек по высоте не искажает форму."""
    shape = [(x, max(_moved_y(y, moves, cfg.eps_m), top)) for x, y in z.shape]
    role = ZoneRole.MAIN if z.role is ZoneRole.PLINTH else z.role  # «цоколь» до карниза
    return _reshaped(z.model_copy(update={"role": role}), shape, cfg)
