"""Навес на столбах (gf#472, `facade: Навес на столбах`, `Кровля навеса`, `Столбы навеса`): кровля
и столбы над крыльцом или террасой. Считает код по параметрам дома (`HouseSpec.porch_roofs`);
модель шага 4 их не ставит и не видит. Лист, дом объёмом и IFC берут отсюда.

Кровля — призма: профиль в вертикальной плоскости выдавлен вдоль оси. Односкатная и плоская —
профиль (вынос, высота) выдавлен вдоль стены; двускатная и вальмовая (вальма строится как
двускатная) — фронтоном наружу: профиль (вдоль стены, высота) — треугольник, выдавлен от стены
наружу, конёк поперёк стены посередине отрезка. Продолжение крыши дома (`main`) — кровля части
дома у этой стены за стену: у карнизной стены скат идёт вниз (профиль вынос–высота), у щипцовой
конёк и скаты идут дальше (сечение щипца, выдавленное наружу) — по `roof.Roofline.height`, второго
механизма кровли нет. Столбы — квадратного сечения на наружном крае, от земли до низа кровли.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from enum import StrEnum
from itertools import combinations, pairwise
from typing import NamedTuple

import shapely

from genfacade import roof
from genfacade.config import Config, House3d, Sheet
from genfacade.derive import CANOPY_EAVE_CLEAR_M
from genfacade.schema import (
    EPS,
    ColumnStyle,
    DeckMaterial,
    Element,
    ElementClass,
    FacadeSheet,
    Point,
    Polygon,
    PorchKind,
    PorchRoof,
    RailingStyle,
    RoofKind,
    StairsSide,
    VariantKind,
)
from genfacade.unfold import plan_corners

BISECT_STEPS = 40  # деление пополам при поиске встречи: точность в доли микрона
# Стилевые размеры террасы (gf#539), м: база и капитель классической колонны, уширение
# постамента крафтсмена, вынос подкоса деревянного столба и шаг балясин/реек.
COLUMN_BASE_M = 0.12
COLUMN_CAP_M = 0.12
COLUMN_FLARE = 1.5
CRAFTSMAN_PEDESTAL_SHARE = 0.38
CRAFTSMAN_PEDESTAL_MAX_M = 0.95
CRAFTSMAN_PEDESTAL_FLARE = 1.8
TIMBER_BRACE_M = 0.42
TIMBER_BRACE_DROP_M = 0.8
BALUSTER_STEP_M = 0.14
VERTICAL_STEP_M = 0.075
CROSS_BAY_M = 1.2


class Part(StrEnum):
    """Что нарисовано на виде стены."""

    ROOF = "roof"
    POST = "post"                  # деревянный столб (брус)
    POST_LIGHT = "post-light"      # белая колонна классики
    POST_STONE = "post-stone"      # каменный постамент крафтсмена
    POST_BRACE = "post-brace"      # подкос деревянного столба
    METAL = "metal"                # металлическая стойка и рама стекла
    DECK = "deck"
    STEP = "step"
    GABLE = "gable"
    WING = "wing"      # боковая стенка вместо столбов (gf#472)
    RAIL = "rail"      # ограждение террасы
    RAIL_PANE = "rail-pane"  # стеклянный экран ограждения
    COLUMN = "column"  # угловая колонна под единой крышей (`corner_posts`)


class Member(NamedTuple):
    """Кусок колонны или ограждения (gf#539): квадратное сечение от точки `a` до `b`.

    План — `a` и `b`, высоты — в этих точках (`za`, `zb`); стороны сечения — `ta` и `tb`. Так
    одна запись задаёт и вертикальный столб (a = b), и сужающийся (ta > tb), и диагональный
    подкос или крестовину (a ≠ b, za ≠ zb). Стеклянный экран (`RAIL_PANE`) — плоскость между
    `a` и `b` от `za` до `zb`, толщина `ta` — глубина рамы.
    """

    part: Part
    a: Point
    b: Point
    za: float
    zb: float
    ta: float
    tb: float


class Post(NamedTuple):
    """Столб: центр в плане и высота — до низа кровли над ним."""

    at: Point
    top: float


class Deck(NamedTuple):
    """Настил под навесом: четыре угла в плане, низ (земля) и верх (чистый пол) по высоте."""

    ring: list[Point]
    z0: float
    z1: float


@dataclass(frozen=True)
class Awning:
    """Навес в плане: левый край отрезка на стене, направление вдоль стены слева направо, наружная
    нормаль, длина и вынос, профиль кровли (пусто — кровля дома уже покрывает весь вынос), столбы,
    сечение столба, настил под ней, вид кровли с учётом вальмы. `outward` — профиль (вдоль стены
    от правого края, высота) выдавлен наружу от `reach` до выноса; иначе — профиль (вынос, высота)
    выдавлен вдоль стены на длину. `reach` и начало профиля вдоль выноса меньше нуля, если кровля
    продолжена за стену внутрь дома — до ската кровли дома (там она скрыта кровлей). `slab` —
    кровля плита постоянной толщины по вертикали, её скаты — плоские грани (`planes`)."""

    left: Point
    u: Point
    n: Point
    length: float
    depth: float
    profile: list[Point]
    posts: list[Post]
    post_m: float
    kind: RoofKind
    outward: bool = False
    reach: float = 0.0
    slab: bool = True
    closed_gable: bool = False
    faces: list[list[roof.Point3]] = field(default_factory=list)
    decks: list[Deck] = field(default_factory=list)
    stairs: list[Deck] = field(default_factory=list)
    wing_walls: list[Deck] = field(default_factory=list)
    rails: list[Member] = field(default_factory=list)
    columns: list[Member] = field(default_factory=list)
    column: ColumnStyle = ColumnStyle.TIMBER
    railing: RailingStyle = RailingStyle.BALUSTERS
    deck: DeckMaterial = DeckMaterial.WOOD

    @property
    def railings(self) -> list[Deck]:
        """Ригели ограждения полосами — прежний вид ограждения: по горизонтальным кускам `rails`.
        Им пользуются проверки и старые вызовы; лист и 3D рисуют куски `rails` по стилю."""
        return [Deck(member_ring(m), min(m.za, m.zb), max(m.za, m.zb))
                for m in self.rails if m.part is Part.RAIL and abs(m.za - m.zb) <= EPS]

    @property
    def footprint(self) -> list[Point]:
        """Четыре угла навеса в плане."""
        a = self.left
        b = (a[0] + self.u[0] * self.length, a[1] + self.u[1] * self.length)
        return [a, b, *((p[0] + self.n[0] * self.depth, p[1] + self.n[1] * self.depth)
                        for p in (b, a))]

    @property
    def origin(self) -> Point:
        """Где начинается выдавливание профиля."""
        if not self.outward:
            return self.left
        return (self.left[0] + self.u[0] * self.length + self.n[0] * self.reach,
                self.left[1] + self.u[1] * self.length + self.n[1] * self.reach)

    @property
    def x_axis(self) -> Point:
        """Куда в плане направлена ось x профиля."""
        return (-self.u[0], -self.u[1]) if self.outward else self.n

    @property
    def sweep(self) -> tuple[Point, float]:
        """Направление выдавливания в плане и его длина."""
        return (self.n, self.depth - self.reach) if self.outward else (self.u, self.length)

    def _at(self, s: float, z: float, k: float) -> roof.Point3:
        """Точка профиля (s вдоль x, высота z) на доле k выдавливания: x, y плана и высота."""
        (dx, dy), run = self.sweep
        (ox, oy), (ax, ay) = self.origin, self.x_axis
        return (ox + ax * s + dx * run * k, oy + ay * s + dy * run * k, z)

    @property
    def planes(self) -> list[list[roof.Point3]]:
        """Низ плиты плоскими гранями (x, y плана, высота) — как скаты кровли дома: так 3D кладёт
        на них тот же рисунок кровли, и навес продолжает скат без шва. Не плита — пусто."""
        if self.faces:
            return list(self.faces)
        if not (self.slab and self.profile):
            return []
        bottom = self.profile[:len(self.profile) // 2]
        return [[self._at(*a, 0), self._at(*b, 0), self._at(*b, 1), self._at(*a, 1)]
                for a, b in pairwise(bottom)]

    @property
    def gable(self) -> list[roof.Point3]:
        """Фронтон двускатного навеса — заполненный треугольник под скатами на наружном торце
        (x, y плана, высота): без него торец плиты открыт и сквозь него видно кровлю дома. Не
        фронтоном наружу, открытый фронтон, вальма, продолжение или не плита — пусто."""
        if not (self.slab and self.outward and self.profile and self.closed_gable):
            return []
        return [self._at(s, z, 1) for s, z in self.profile[:len(self.profile) // 2]]


class Frame(NamedTuple):
    """Отрезок стены: левый край, вдоль стены, наружу."""

    left: Point
    u: Point
    n: Point

    def at(self, x: float, d: float) -> Point:
        """Точка плана: x вдоль стены от левого края, d от стены наружу."""
        return (self.left[0] + self.u[0] * x + self.n[0] * d,
                self.left[1] + self.u[1] * x + self.n[1] * d)


def find(sheet: FacadeSheet, cfg: Config) -> list[Awning]:
    """Навесы дома; нет — пусто."""
    if not sheet.spec.porch_roofs:
        return []
    house = roof.roofs(sheet)
    return [_awning(sheet, house, p, cfg) for p in sheet.spec.porch_roofs]


def corner_posts(sheet: FacadeSheet, cfg: Config) -> list[Post]:
    """Свободно стоящие угловые колонны в открытых углах выреза под единой крышей
    (`roof.unified`): угол внешнего габарита, не занятый стенами дома, получает колонну до
    карниза."""
    if not sheet.spec.roof.unified or len(sheet.facades) <= roof.RECT_SIDES:
        return []
    corners = plan_corners([f.side for f in sheet.facades])
    body = shapely.Polygon(corners)
    xs, ys = [c[0] for c in corners], [c[1] for c in corners]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    half = cfg.sheet.porch_roof.wing_wall_m / 2
    out = []
    for cx, cy in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        if body.distance(shapely.Point(cx, cy)) <= cfg.sheet.porch_roof.wing_wall_m:
            continue
        px = cx + half if abs(cx - x0) <= EPS else cx - half
        py = cy + half if abs(cy - y0) <= EPS else cy - half
        out.append(Post((px, py), sheet.spec.eaves_m))
    return out


def _awning(sheet: FacadeSheet, house: roof.HouseRoof | None, p: PorchRoof,
            cfg: Config) -> Awning:
    wall, u, length = roof.axis(plan_corners([f.side for f in sheet.facades]), p.side)
    n = (u[1], -u[0])
    frame = Frame((wall[0] + u[0] * p.x_m[0], wall[1] + u[1] * p.x_m[0]), u, n)
    cover = _cover(sheet, _line(sheet, house, p), frame, (p.x_m[0], p.x_m[1], length))
    if house is not None:
        cover = cover._replace(surface=roof.surface(house))
    made = _continued if p.kind is PorchKind.MAIN else _own
    found = made(frame, p, cover, cfg.sheet)
    styled = cfg.styles.porch(sheet.spec.style)
    style = (p.column_style or styled.column, p.railing_style or styled.railing,
             p.deck_material or styled.deck)
    decks = _decks(sheet, p, frame, cfg)
    stairs = _stairs(sheet, p, frame, cfg)
    walls = _wing_walls(sheet, p, frame, (cfg, cover)) if p.wing_walls else []
    rails = (_railings(sheet, p, frame, (cfg, found.posts, stairs, style[1]))
             if p.railing else [])
    posts = [] if p.wing_walls else found.posts
    columns = _columns(posts, u, _base_of(decks), cfg.sheet.porch_roof.post_m, style[0])
    return replace(found, posts=posts, decks=decks, stairs=stairs, wing_walls=walls,
                   rails=rails, columns=columns, column=style[0], railing=style[1],
                   deck=style[2])


def _base_of(decks: list[Deck]) -> float:
    """Низ столба: верх настила, если он есть, — столб стоит на нём, а не пробивает до земли."""
    return max((d.z1 for d in decks), default=0.0)


def _overlaps(e: Element, x0: float, x1: float) -> bool:
    """Элемент стены пересекается с отрезком [x0, x1] вдоль стены."""
    return min(e.x_m + e.w_m, x1) - max(e.x_m, x0) > EPS


def _deck_doors(sheet: FacadeSheet, p: PorchRoof, cfg: Config) -> list[Element]:
    """Двери отрезка стены под навесом при поднятом поле (`checks.porch_min_m`)."""
    if sheet.spec.plinth_m <= cfg.checks.porch_min_m:
        return []
    return [e for e in sheet.facades[p.side].elements if e.cls is ElementClass.DOOR
            and _overlaps(e, p.x_m[0], p.x_m[1])]


def _porch_marks(sheet: FacadeSheet, p: PorchRoof) -> list[Element]:
    """Размеченные крыльца (`porch`) отрезка стены под навесом."""
    return [e for e in sheet.facades[p.side].elements if e.cls is ElementClass.PORCH
            and _overlaps(e, p.x_m[0], p.x_m[1])]


def _has_deck(sheet: FacadeSheet, p: PorchRoof, cfg: Config) -> bool:
    """Нужен ли настил под навесом: пол выше допуска и есть дверь, панорамный выход или
    размеченный `porch`."""
    if sheet.spec.plinth_m <= cfg.checks.porch_min_m:
        return False
    panoramic = any(e.cls is ElementClass.WINDOW and e.variant is not None
                    and e.variant.kind is VariantKind.PANORAMIC
                    and _overlaps(e, p.x_m[0], p.x_m[1])
                    for e in sheet.facades[p.side].elements)
    return bool(_deck_doors(sheet, p, cfg) or _porch_marks(sheet, p) or panoramic)


def _deck_span(sheet: FacadeSheet, p: PorchRoof, cfg: Config) -> tuple[float, float]:
    """Края настила вдоль стены (метры от левого края стены): по размеченным столбам (внешние
    грани), иначе по отрезку навеса — с обрезкой свесов кровли, выходящих за стену."""
    if len(p.post_x_m) >= 2:
        half = cfg.sheet.porch_roof.post_m / 2
        return min(p.post_x_m) - half, max(p.post_x_m) + half
    length = sheet.facades[p.side].side.length_m
    if p.x_m[0] < length - EPS and p.x_m[1] > EPS and (
            p.x_m[0] < -EPS or p.x_m[1] > length + EPS):
        return max(p.x_m[0], 0.0), min(p.x_m[1], length)
    return p.x_m


def _decks(sheet: FacadeSheet, p: PorchRoof, frame: Frame, cfg: Config) -> list[Deck]:
    """Настил террасы под навесом (`Настил под навесом`): площадка от стены до наружного края
    навеса по ширине крыльца/столбов, от земли до чистого пола."""
    if not _has_deck(sheet, p, cfg):
        return []
    dx0, dx1 = _deck_span(sheet, p, cfg)
    a, b = dx0 - p.x_m[0], dx1 - p.x_m[0]
    ring = [frame.at(a, 0.0), frame.at(b, 0.0), frame.at(b, p.depth_m), frame.at(a, p.depth_m)]
    return [Deck(ring, 0.0, sheet.spec.plinth_m)]


def _merged_spans(raw: list[tuple[float, float]]) -> list[list[float]]:
    """Объединяет перекрывающиеся отрезки (a, b), отбрасывая пустые."""
    spans: list[list[float]] = []
    for a, b in sorted(raw):
        if b - a <= EPS:
            continue
        if spans and a - spans[-1][1] <= EPS:
            spans[-1][1] = max(spans[-1][1], b)
        else:
            spans.append([a, b])
    return spans


def _side_stairs(p: PorchRoof, frame: Frame, span: tuple[float, float],
                 step_cfg: tuple[float, House3d]) -> list[Deck]:
    """Ступени сбоку от настила (слева `LEFT` или справа `RIGHT`): идут от бокового края настила
    вдоль стены наружу на ширину глубины настила."""
    top, look = step_cfg
    risers = max(1, math.ceil(top / look.riser_m - EPS))
    edge = (span[0] if p.stairs is StairsSide.LEFT else span[1]) - p.x_m[0]
    sign = -1.0 if p.stairs is StairsSide.LEFT else 1.0
    out = []
    for i in range(risers - 1, 0, -1):
        far = edge + sign * (risers - i) * look.tread_m
        x0, x1 = sorted((edge, far))
        ring = [frame.at(x0, 0.0), frame.at(x1, 0.0), frame.at(x1, p.depth_m),
                frame.at(x0, p.depth_m)]
        out.append(Deck(ring, 0.0, i * top / risers))
    return out


def _stairs(sheet: FacadeSheet, p: PorchRoof, frame: Frame, cfg: Config) -> list[Deck]:
    """Ступени настила (`Настил под навесом`): при `NONE` их нет; при `LEFT`/`RIGHT` — сбоку;
    иначе — по размеченным `porch` отрезка (если есть), а без них — напротив дверей с запасом
    `checks.porch_pad_m`."""
    if p.stairs is StairsSide.NONE or not _has_deck(sheet, p, cfg):
        return []
    look, pad, top = cfg.drawing.house3d, cfg.checks.porch_pad_m, sheet.spec.plinth_m
    dx0, dx1 = _deck_span(sheet, p, cfg)
    if p.stairs in (StairsSide.LEFT, StairsSide.RIGHT):
        return _side_stairs(p, frame, (dx0, dx1), (top, look))
    marks = _porch_marks(sheet, p)
    raw = ([(max(e.x_m, dx0), min(e.x_m + e.w_m, dx1)) for e in marks] if marks else
           [(max(d.x_m - pad, dx0), min(d.x_m + d.w_m + pad, dx1))
            for d in _deck_doors(sheet, p, cfg)])
    risers = max(1, math.ceil(top / look.riser_m - EPS))
    out = []
    for a, b in _merged_spans(raw):
        a, b = a - p.x_m[0], b - p.x_m[0]
        for i in range(risers - 1, 0, -1):
            far = p.depth_m + (risers - i) * look.tread_m
            ring = [frame.at(a, p.depth_m), frame.at(b, p.depth_m), frame.at(b, far),
                    frame.at(a, far)]
            out.append(Deck(ring, 0.0, i * top / risers))
    return out


def _box_ring(frame: Frame, xs: tuple[float, float], ds: tuple[float, float]) -> list[Point]:
    """Прямоугольник в плане в координатах отрезка навеса: x вдоль стены, d от стены."""
    return [frame.at(xs[0], ds[0]), frame.at(xs[1], ds[0]),
            frame.at(xs[1], ds[1]), frame.at(xs[0], ds[1])]


def _wing_walls(sheet: FacadeSheet, p: PorchRoof, frame: Frame,
                ctx: tuple[Config, "Cover"]) -> list[Deck]:
    """Боковые стенки-продолжения вместо столбов (`wing_walls = true`): две вертикальные стенки
    толщиной `wing_wall_m` по краям настила от земли до карниза/низа кровли."""
    cfg, cover = ctx
    dx0, dx1 = _deck_span(sheet, p, cfg)
    t = cfg.sheet.porch_roof.wing_wall_m
    top = cover.eaves if p.kind is PorchKind.MAIN else p.bottom_m
    a, b = dx0 - p.x_m[0], dx1 - p.x_m[0]
    return [Deck(_box_ring(frame, xs, (0.0, p.depth_m)), 0.0, top)
            for xs in ((a, a + t), (b - t, b))]


def _railings(sheet: FacadeSheet, p: PorchRoof, frame: Frame,
              ctx: tuple[Config, list[Post], list[Deck], RailingStyle]) -> list[Member]:
    """Ограждение террасы (`railing = true`): ригели по бокам и между соседними столбами спереди,
    пропуская пролёт, где выходит лестница; вид заполнения — стиль дома (gf#539)."""
    cfg, posts, stairs, style = ctx
    if not _has_deck(sheet, p, cfg):
        return []
    look, floor = cfg.sheet.porch_roof, sheet.spec.plinth_m
    bar, h = look.railing_bar_m, look.railing_h_m
    dx0, dx1 = _deck_span(sheet, p, cfg)
    a, b = dx0 - p.x_m[0], dx1 - p.x_m[0]
    xs = sorted([(q.at[0] - frame.left[0]) * frame.u[0] + (q.at[1] - frame.left[1]) * frame.u[1]
                 for q in posts]) or [a + bar / 2, b - bar / 2]
    d_rail = (max(p.depth_m - _inset(p, cfg.sheet) - look.post_m / 2, look.post_m / 2)
              if posts else p.depth_m - bar / 2)
    x_lo, x_hi = xs[0], xs[-1]
    spans = [(frame.at(x, 0.0), frame.at(x, d_rail)) for x in (x_lo, x_hi)]
    stair_xs = [((pt[0] - frame.left[0]) * frame.u[0] + (pt[1] - frame.left[1]) * frame.u[1])
                for s in stairs for pt in s.ring]
    s_lo, s_hi = (min(stair_xs), max(stair_xs)) if stair_xs else (math.inf, -math.inf)
    spans += [(frame.at(x0, d_rail), frame.at(x1, d_rail))
              for x0, x1 in pairwise(xs) if min(x1, s_hi) - max(x0, s_lo) <= EPS]
    return [m for q0, q1 in spans for m in _rail_members(q0, q1, floor, style, bar, h)]


def _along(a: Point, b: Point, t: float) -> Point:
    """Точка на отрезке `a`–`b` в доле `t`."""
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def _rail_members(a: Point, b: Point, floor: float, style: RailingStyle, bar: float,
                  h: float) -> list[Member]:
    """Ограждение одного пролёта между точками плана `a` и `b`: ригели и заполнение по стилю."""
    top, bottom = floor + h, floor + bar / 2
    edge = Part.METAL if style is RailingStyle.GLASS else Part.RAIL
    out = [Member(edge, a, b, top, top, bar, bar),
           Member(edge, a, b, bottom, bottom, bar, bar)]
    length = math.dist(a, b)
    if style is RailingStyle.GLASS:
        out += [Member(Part.METAL, q, q, bottom, top, bar, bar) for q in (a, b)]
        out.append(Member(Part.RAIL_PANE, a, b, floor + bar, top - bar / 2, bar / 3, bar / 3))
        return out
    step = VERTICAL_STEP_M if style is RailingStyle.VERTICAL else BALUSTER_STEP_M
    if style is RailingStyle.CROSS:
        bays = max(1, math.ceil(length / CROSS_BAY_M))
        for i in range(bays):
            p0, p1 = _along(a, b, i / bays), _along(a, b, (i + 1) / bays)
            out += [Member(Part.RAIL, p0, p1, bottom, top, bar / 2, bar / 2),
                    Member(Part.RAIL, p1, p0, bottom, top, bar / 2, bar / 2)]
        return out
    count = max(1, round(length / step))
    width = bar * (0.55 if style is RailingStyle.BALUSTERS else 0.33)
    out += [Member(Part.RAIL, q, q, bottom, top, width, width)
            for q in (_along(a, b, i / count) for i in range(count + 1))]
    return out


def _columns(posts: list[Post], u: Point, base: float, post_m: float,
             style: ColumnStyle) -> list[Member]:
    """Колонны навеса по стилю (gf#539): классика — база и капитель, брус — подкосы, крафтсмен —
    широкий постамент и сужающийся столб, сталь — тонкая тёмная стойка."""
    return [m for q in posts for m in _column(q, u, base, post_m, style)]


def _column(q: Post, u: Point, base: float, post_m: float, style: ColumnStyle) -> list[Member]:
    """Куски одной колонны: `q.at` — центр в плане, `q.top` — верх под кровлей."""
    c, top = q.at, q.top
    height = max(top - base, post_m)
    if style is ColumnStyle.CLASSIC:
        neck, cap = min(COLUMN_BASE_M, height / 4), min(COLUMN_CAP_M, height / 4)
        wide = post_m * COLUMN_FLARE
        return [Member(Part.POST_LIGHT, c, c, base, base + neck, wide, wide),
                Member(Part.POST_LIGHT, c, c, base + neck, top - cap, post_m, post_m),
                Member(Part.POST_LIGHT, c, c, top - cap, top, wide, wide)]
    if style is ColumnStyle.CRAFTSMAN:
        ped = min(CRAFTSMAN_PEDESTAL_MAX_M, height * CRAFTSMAN_PEDESTAL_SHARE)
        out = [Member(Part.POST_STONE, c, c, base, base + ped,
                      post_m * CRAFTSMAN_PEDESTAL_FLARE, post_m * CRAFTSMAN_PEDESTAL_FLARE)]
        if top > base + ped:
            out.append(Member(Part.POST, c, c, base + ped, top, post_m, post_m * 0.62))
        return out
    if style is ColumnStyle.STEEL:
        thin = post_m * 0.42
        return [Member(Part.METAL, c, c, base, top, thin, thin)]
    drop = min(TIMBER_BRACE_DROP_M, height * 0.45)
    out = [Member(Part.POST, c, c, base, top, post_m, post_m)]
    for side in (-1.0, 1.0):
        end = (c[0] + u[0] * TIMBER_BRACE_M * side, c[1] + u[1] * TIMBER_BRACE_M * side)
        out.append(Member(Part.POST_BRACE, c, end, top - drop, top,
                          post_m * 0.35, post_m * 0.35))
    return out


def _eave_low_at(house: roof.HouseRoof, k: int, x: float) -> float | None:
    """Нижняя кромка свеса на карнизной стороне k в координате x; на щипцовой стене — None."""
    spans = house.spans[k]
    span = next((s for s in spans if s.x0 - EPS <= x <= s.x1 + EPS), spans[0])
    line = house.parts[span.part]
    _, u, _ = roof.axis(house.corners, k)
    inward = (-u[1], u[0])
    slope = next((s for s in line.slopes
                  if math.dist(s.inward, inward) <= EPS and line.slope_base(s) <= line.eaves + EPS),
                 None)
    if slope is None:
        return None
    return line.slope_base(slope) - line.slope_rise(slope) * line.overhang


def _low_eave_canopies(sheet: FacadeSheet) -> dict[int, set[str]]:
    """Козырьки дверей под низкой кромкой свеса карнизной стены (gf#562): если кромка свеса не
    выше верха двери + 0,3 м (или верха козырька), отдельный козырёк убирается."""
    house = roof.roofs(sheet)
    if house is None:
        return {}
    gone: dict[int, set[str]] = {}
    for k, f in enumerate(sheet.facades):
        by_id = {e.id: e for e in f.elements}
        for e in f.elements:
            if e.cls is not ElementClass.CANOPY:
                continue
            eave_low = _eave_low_at(house, k, e.x_m + e.w_m / 2)
            if eave_low is None:
                continue
            door = by_id.get(e.parent) if e.parent is not None else None
            limit = (door.y_m + door.h_m + CANOPY_EAVE_CLEAR_M) if door is not None else (
                e.y_m + e.h_m)
            if eave_low <= limit + EPS:
                gone.setdefault(k, set()).add(e.id)
    return gone


def settled(sheet: FacadeSheet, cfg: Config) -> FacadeSheet:
    """Лист без крылец и козырьков двери, что слились с навесом или попадают под низкий свес
    кровли (gf#562): у двери или размеченного крыльца на настиле площадка — сам настил, а ступени
    идут от его края; козырёк (`canopy`) в отрезке навеса или под низкой кромкой свеса убирается."""
    gone = _low_eave_canopies(sheet)
    for p in sheet.spec.porch_roofs:
        ids = gone.setdefault(p.side, set())
        ids.update(e.id for e in sheet.facades[p.side].elements
                   if e.cls is ElementClass.CANOPY and _overlaps(e, p.x_m[0], p.x_m[1]))
        if _has_deck(sheet, p, cfg):
            ids.update(e.id for e in _porch_marks(sheet, p))
    if not any(gone.values()):
        return sheet
    facades = [f.model_copy(update={"elements": [e for e in f.elements
                                                 if e.id not in gone.get(k, ())]})
               for k, f in enumerate(sheet.facades)]
    return sheet.model_copy(update={"facades": facades})


def _inset(p: PorchRoof, cfg: Sheet) -> float:
    """Свес кровли за столбы: из настроек, но не больше доли выноса `max_inset_share`."""
    return min(cfg.porch_roof.overhang_m, p.depth_m * cfg.porch_roof.max_inset_share)


def _posts_at(p: PorchRoof, size: float, inset: float) -> list[float]:
    """Положения столбов вдоль отрезка от левого края: по разметке (`post_x_m`), иначе равномерно,
    крайние — на свес от краёв кровли."""
    length = p.x_m[1] - p.x_m[0]
    if p.post_x_m and p.posts:
        return [c - p.x_m[0] for c in p.post_x_m]
    lo = min(inset + size / 2, length / 2)
    if p.posts == 1:
        return [length / 2]
    return [lo + i * (length - 2 * lo) / (p.posts - 1) for i in range(p.posts)]


def _slab(bottom: list[Point], thick: float) -> list[Point]:
    """Профиль плиты: нижняя линия и она же, поднятая по вертикали на толщину кровли."""
    return bottom + [(s, z + thick) for s, z in reversed(bottom)]


def _tilt(p: PorchRoof, kind: RoofKind, cover: "Cover", cfg: Sheet) -> float:
    """Тангенс уклона ската навеса: как у кровли дома, если разметка (высоты верха и низа)
    расходится с ним не больше `pitch_tol_deg`; больше — по разметке («козырёк обычно параллелен
    крыше, либо явно видно, что нет»). Плоская — без уклона."""
    if kind is RoofKind.FLAT:
        return 0.0
    run = p.depth_m if kind is RoofKind.SHED else (p.x_m[1] - p.x_m[0]) / 2
    marked = max(p.top_m - cfg.roof.thickness_m - p.bottom_m, 0.0) / run
    gap = abs(math.degrees(math.atan(marked)) - math.degrees(math.atan(cover.rise)))
    return cover.rise if gap <= cfg.porch_roof.pitch_tol_deg else marked


class Probe(NamedTuple):
    """Где искать встречу кровли навеса с кровлей дома: точка плана по (x вдоль стены, d от неё),
    x поперёк отрезка, шаг и предел поиска внутрь дома."""

    at: Callable[[float, float], Point]
    xs: list[float]
    step: float
    limit: float


def _probe(frame: Frame, length: float, cfg: Sheet) -> Probe:
    look, n = cfg.porch_roof, cfg.porch_roof.meet_samples
    return Probe(frame.at, [length * i / (n - 1) for i in range(n)], look.meet_step_m,
                 look.meet_max_m)


class Meet(NamedTuple):
    """Встреча верха плиты с кровлей дома на одном x вдоль стены: глубина (≤ 0), нашлась ли она и
    запас кровли над плитой там (≥ 0 — встретила; иначе — наименьшее превышение плиты)."""

    d: float
    found: bool
    gap: float


def _inward(cover: "Cover", probe: Probe, top: Callable[[float, float], float]) -> float:
    """Насколько (меньше нуля) продлить кровлю навеса за стену внутрь дома: верх плиты `top(x, d)`
    идёт внутрь, пока не упрётся в настоящую кровлю дома (`cover.surface`: со скатом, коньком и
    вальмами, а не в плоскость одного ската). Участок плиты выше пика кровли её не встречает и
    конец продления не определяет — он по остальным участкам. Не встретила нигде (плита выше дома
    или параллельна скату) — там, где плита ближе всего к кровле, при равенстве — у стены. Щипцовая
    стена, плоская крыша — кровля кончается на стене."""
    if not cover.sloped or cover.rise <= EPS:
        return 0.0
    found = [_meets(cover, probe, x, top) for x in probe.xs]
    if any(m.found for m in found):
        return min(m.d for m in found if m.found)
    return max(found, key=lambda m: (round(m.gap, 3), m.d)).d


def _meets(cover: "Cover", probe: Probe, x: float, top: Callable[[float, float], float]) -> Meet:
    """Где верх плиты на расстоянии x вдоль стены встречает кровлю дома: первая точка, где кровля
    не ниже плиты; нет — где плита ближе всего к кровле."""
    def gap(d: float) -> float | None:
        z = cover.surface(probe.at(x, d))
        return None if z is None else z - top(x, d)

    prev, d, near = 0.0, 0.0, Meet(0.0, False, -math.inf)
    while d > -probe.limit:
        g = gap(d)
        if g is not None and g >= 0:
            return Meet(_bisect(gap, prev, d), True, g)
        if g is not None and g > near.gap + EPS:
            near = Meet(d, False, g)
        prev, d = d, d - probe.step
    return near


def _bisect(gap: Callable[[float], float | None], above: float, below: float) -> float:
    """Точка между `above` (кровля ниже плиты) и `below` (не ниже), где они сходятся; они совпали
    (встреча у стены) — она."""
    for _ in range(BISECT_STEPS):
        mid = (above + below) / 2
        g = gap(mid)
        above, below = (above, mid) if g is not None and g >= 0 else (mid, below)
    return below


def _hip_faces(frame: Frame, geom: tuple[float, float, float],
               slope: tuple[float, float]) -> list[list[roof.Point3]]:
    """Три ската вальмового навеса: передний (вальма) и два боковых. При глубине больше
    полуширины передний скат — треугольник до конька, боковые — трапеции; при мелком выносе
    передний — трапеция, боковые — треугольники."""
    length, depth, reach = geom
    lo, tilt = slope
    half, apex = length / 2, depth - length / 2

    def pt(x: float, d: float, z: float) -> roof.Point3:
        q = frame.at(x, d)
        return (q[0], q[1], z)

    fl, fr = pt(0.0, depth, lo), pt(length, depth, lo)
    bl, br = pt(0.0, reach, lo), pt(length, reach, lo)
    if apex > reach + EPS:
        rz = lo + tilt * half
        a, b = pt(half, apex, rz), pt(half, reach, rz)
        return [[fl, fr, a], [bl, fl, a, b], [fr, br, b, a]]
    w = max(depth - reach, 0.0)
    tz = lo + tilt * w
    al, ar = pt(w, reach, tz), pt(length - w, reach, tz)
    return [[fl, fr, ar, al], [bl, fl, al], [fr, br, ar]]


def _own(frame: Frame, p: PorchRoof, cover: "Cover", cfg: Sheet) -> Awning:
    """Кровля своего вида: уклон — как у дома или по разметке (`_tilt`), край кровли на высоте низа
    с вида (`bottom_m`); верх у стены продлён до настоящей кровли дома (`_inward`), дыры между
    навесом и кровлей нет, а за коньком и вальмой кровля навеса не торчит над домом."""
    thick, d, length = cfg.roof.thickness_m, p.depth_m, p.x_m[1] - p.x_m[0]
    lo = p.bottom_m
    kind = RoofKind(p.kind)
    roof_frame = (Frame(frame.at(-cover.pad[0], 0.0), frame.u, frame.n)
                  if kind is RoofKind.HIP else frame)
    roof_len = length + (sum(cover.pad) if kind is RoofKind.HIP else 0.0)
    probe = _probe(roof_frame, roof_len, cfg)
    tilt = _tilt(p, kind, cover, cfg)
    reach, slab, faces = 0.0, kind is not RoofKind.FLAT, []
    outward = kind in (RoofKind.GABLE, RoofKind.HIP)
    if outward:
        # У вальмы толщина плиты та же, что у кровли дома, поэтому ищем встречу одноимённых граней
        # (без `+ thick`), иначе конёк навеса на угле не доходит до ребра вальмы дома.
        lift = 0.0 if kind is RoofKind.HIP else thick
        reach = _inward(cover, probe, lambda x, at: lo + tilt * min(x, roof_len - x) + lift)
        profile = _slab([(0.0, lo), (roof_len / 2, lo + tilt * roof_len / 2), (roof_len, lo)],
                        thick)
        if kind is RoofKind.HIP:
            faces = _hip_faces(roof_frame, (roof_len, d, reach), (lo, tilt))
    elif kind is RoofKind.SHED:
        top = _inward(cover, probe, lambda x, at: lo + tilt * (d - at) + thick)
        profile = _slab([(top, lo + tilt * (d - top)), (d, lo)], thick)
    else:
        top, hi = _inward(cover, probe, lambda x, at: lo), lo + max(p.top_m - lo, thick)
        profile = [(top, lo), (d, lo), (d, hi), (top, hi)]

    pad_l = cover.pad[0] if kind is RoofKind.HIP else 0.0

    def under(x: float, at: float) -> float:
        rx = x + pad_l
        if kind is RoofKind.HIP:
            return lo + tilt * min(rx, roof_len - rx, max(d - at, 0.0))
        return lo + tilt * (min(x, length - x) if kind is RoofKind.GABLE else
                            d - at if kind is RoofKind.SHED else 0.0)
    closed = kind is RoofKind.GABLE and not p.open_gable
    return Awning(roof_frame.left, roof_frame.u, roof_frame.n, roof_len, d, profile,
                  _posts(frame, p, cfg, under), cfg.porch_roof.post_m, kind,
                  outward, reach, slab, closed_gable=closed, faces=faces)


def _posts(frame: Frame, p: PorchRoof, cfg: Sheet,
           under: Callable[[float, float], float]) -> list[Post]:
    """Столбы на свес внутрь от наружного края кровли; высота каждого — `under(x, d)`: низ кровли
    над ним."""
    size, inset = cfg.porch_roof.post_m, _inset(p, cfg)
    out = max(p.depth_m - inset - size / 2, size / 2)
    return [Post(frame.at(x, out), under(x, out)) for x in _posts_at(p, size, inset)]


# ——— продолжение крыши дома ———

def _line(sheet: FacadeSheet, house: roof.HouseRoof | None, p: PorchRoof) -> roof.Roofline | None:
    """Скаты части дома, к стене которой примыкает навес: часть — по участку стороны, что
    накрывает середину отрезка. Крыши нет (плоская) — None."""
    if house is None:
        return None
    mid = (p.x_m[0] + p.x_m[1]) / 2
    spans = house.spans[p.side]
    span = next((s for s in spans if s.x0 - EPS <= mid <= s.x1 + EPS), spans[0])
    return house.parts[span.part]


class Cover(NamedTuple):
    """Кровля у стены навеса: скаты части дома (нет — плоская), высота низа над точкой плана, скат
    идёт от этой стены, свес дома у этой стены и вдоль неё, вид кровли дома, карниз и рост высоты
    на метр глубины, на сколько кровля дома выступает за край стены вида на концах отрезка (слева,
    справа; нуль — конец отрезка не у края стены), высота настоящей кровли дома над точкой плана
    (`roof.surface`; нет кровли — None)."""

    line: roof.Roofline | None
    height: Callable[[Point], float]
    sloped: bool
    reach: float
    kind: RoofKind
    eaves: float
    rise: float
    pad: tuple[float, float]
    surface: Callable[[Point], float | None] = lambda pt: None


def _edge_pad(x0: float, x1: float, wall_len: float, side: float) -> tuple[float, float]:
    """Прибавка к краям отрезка [x0, x1] для продолжения крыши (`main`), чтобы на углах стены
    край навеса совпал ровно с краем основной кровли (один свес `side`, без удвоения, если
    разметка уже включает свес)."""
    left = x0 + side if x0 <= EPS and x1 > EPS else 0.0
    right = (wall_len + side) - x1 if x1 >= wall_len - EPS and x0 < wall_len - EPS else 0.0
    return left, right


def _cover(sheet: FacadeSheet, line: roof.Roofline | None, frame: Frame,
           span: tuple[float, float, float]) -> Cover:
    """Кровля у стены; плоской крыши нет — плита на уровне карниза со свесом из крыши дома."""
    spec = sheet.spec
    if line is None:
        over = spec.roof.overhang_m
        return Cover(None, lambda pt: spec.eaves_m, True, over, RoofKind.FLAT, spec.eaves_m, 0.0,
                     _edge_pad(*span, over))
    sloped = any(math.dist(s.inward, (-frame.n[0], -frame.n[1])) <= EPS for s in line.slopes)
    side = line.gable_overhang if sloped else line.overhang
    return Cover(line, line.height, sloped, line.overhang if sloped else line.gable_overhang,
                 spec.roof.kind, line.eaves, line.rise, _edge_pad(*span, side))


def _continued(frame: Frame, p: PorchRoof, cover: Cover, cfg: Sheet) -> Awning:
    """Навес — продолжение крыши. Скат от этой стены — карнизная стена: скат продолжается вниз
    за свес. Иначе щипцовая: сечение щипца выдавлено наружу. Кровля шире отрезка на свес дома там,
    где отрезок доходит до края стены, — как кровля дома."""
    size, inset = cfg.porch_roof.post_m, _inset(p, cfg)
    reach, out = min(cover.reach, p.depth_m), p.depth_m - inset - size / 2
    posts = [Post(frame.at(x, out), cover.height(frame.at(x, out if cover.sloped else 0.0)))
             for x in _posts_at(p, size, inset)]
    wide = Frame(frame.at(-cover.pad[0], 0.0), frame.u, frame.n)
    length = p.x_m[1] - p.x_m[0] + sum(cover.pad)
    profile = _continued_profile(cover, wide, (reach, p.depth_m, length), cfg.roof.thickness_m)
    return Awning(wide.left, wide.u, wide.n, length, p.depth_m, profile, posts, size, cover.kind,
                  not cover.sloped, reach)


def _continued_profile(cover: Cover, frame: Frame, size: tuple[float, float, float],
                       thick: float) -> list[Point]:
    """Профиль продолжения: от свеса дома до выноса — скат вниз (профиль вынос–высота) или
    сечение щипца (вдоль стены от правого края–высота); вынос не больше свеса — кровли нет.
    `size` — свес дома у стены, вынос навеса, длина кровли вдоль стены."""
    reach, depth, length = size
    if depth - reach <= EPS:
        return []
    if cover.sloped:
        return _slab([(d, cover.height(frame.at(length / 2, d))) for d in (reach, depth)], thick)
    if cover.line is None:  # плоская кровля дома — сечение щипца не строят
        return []
    xs = sorted(_breaks(cover.line, frame, length), reverse=True)
    return _slab([(length - x, cover.height(frame.at(x, 0.0))) for x in xs], thick)


def _breaks(line: roof.Roofline, frame: Frame, length: float) -> set[float]:
    """Где вдоль стены сечение щипца ломается: концы отрезка и места, где два ската равны по
    высоте (конёк)."""
    base = frame.at(0.0, 0.0)
    rate = [(s.depth(base), s.depth(frame.at(1.0, 0.0)) - s.depth(base)) for s in line.slopes]
    xs = {0.0, length}
    for (c1, k1), (c2, k2) in combinations(rate, 2):
        if abs(k1 - k2) > EPS and 0 < (x := (c2 - c1) / (k1 - k2)) < length:
            xs.add(x)
    return xs


# ——— на виде стены ———

def view(awnings: list[Awning], corners: list[Point], k: int,
         corner: list[Post] | None = None, column_m: float = 0.0,
         cover: list[Polygon] | None = None
         ) -> list[tuple[Part, Polygon]]:
    """Навесы на виде стены k (x вдоль стены слева направо, y — высота): у стены вида — кровля
    и столбы спереди, в том числе в открытом дворе. У перпендикулярной — профиль в передней
    половине дома, у противоположной навес скрыт. Угловые колонны `corner` (под единой крышей) — в
    передней половине вида, шириной `column_m`. `cover` — кровля дома в координатах стены."""
    at, toward, front = roof.view_frame(corners, k)
    u = roof.axis(corners, k)[1]
    out: list[tuple[Part, Polygon]] = []
    plan = [at(p) for p in corners]
    for a in awnings:
        depth = max(at(p)[1] for p in a.footprint)
        along = a.n[0] * toward[0] + a.n[1] * toward[1]
        side = abs(along) <= EPS and depth >= front - EPS
        if not side and along <= 1 - EPS:
            continue
        pieces = _side(a, at) if side else _front(a, at)
        out.extend((part, visible) for part, shape in pieces
                   for visible in roof.visible_strips(shape, depth, plan))
        if side and a.profile:
            sign = a.n[0] * u[0] + a.n[1] * u[1]
            profile = _side_profile(a, at, sign, cover)
            shapes = _visible_profile(profile, (at(a.left)[0], sign), cover, (depth, plan))
            out.extend((Part.ROOF, q) for q in shapes)
    for p in corner or ():
        x, depth = at(p.at)
        if depth >= front - EPS:  # колонна за домом не видна
            out.append((Part.COLUMN, _rect(x - column_m / 2, 0.0, x + column_m / 2, p.top)))
    return out


def member_ring(m: Member) -> list[Point]:
    """Четыре угла в плане вокруг отрезка `a`–`b` шириной `ta`: полоса ригеля/столба."""
    half = m.ta / 2
    dx, dy = m.b[0] - m.a[0], m.b[1] - m.a[1]
    length = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / length * half, dx / length * half
    return [(m.a[0] - nx, m.a[1] - ny), (m.b[0] - nx, m.b[1] - ny),
            (m.b[0] + nx, m.b[1] + ny), (m.a[0] + nx, m.a[1] + ny)]


def _member_view(m: Member, at: roof.PlanToView) -> tuple[Part, Polygon] | None:
    """Кусок колонны или ограждения на виде: полоса по ширине в плане (столб — вертикаль,
    крестовина — наклонная). Стеклянный экран — четырёхугольник от низа до верха."""
    xa, xb = at(m.a)[0], at(m.b)[0]
    za, zb = m.za, m.zb
    if m.part is Part.RAIL_PANE:
        return (m.part, [(xa, za), (xb, za), (xb, zb), (xa, zb)])
    if abs(xa - xb) <= EPS:
        wide = max(m.ta, m.tb) / 2
        x = (xa + xb) / 2
        return (m.part, _rect(x - wide, min(za, zb), x + wide, max(za, zb)))
    return (m.part, [(xa - m.ta / 2, za), (xb - m.tb / 2, zb),
                     (xb + m.tb / 2, zb), (xa + m.ta / 2, za)])


def _members_view(members: list[Member], at: roof.PlanToView) -> list[tuple[Part, Polygon]]:
    """Куски колонн и ограждений на виде стены."""
    return [found for m in members if (found := _member_view(m, at)) is not None]


def _front(a: Awning, at: roof.PlanToView) -> list[tuple[Part, Polygon]]:
    """Спереди: настил, столбы от земли и кровля — сечение (фронтон) или полоса между низом и
    верхом. Заполненный фронтон двускатного навеса закрывает столбы за ним."""
    out = _decks_view(a, at, low_first=False)
    out += _members_view(a.columns, at)
    if not a.profile:
        return out
    if a.outward:
        x0 = at(a.origin)[0]
        sign = a.x_axis[0] * a.u[0] + a.x_axis[1] * a.u[1]
        band = [(x0 + s * sign, z) for s, z in a.profile]
        if a.kind is RoofKind.HIP:
            top = band[len(band) // 2:]
            tri = [(band[0][0], band[0][1]), (band[len(band) // 2 - 1][0], band[0][1]), *top]
            return out + [(Part.ROOF, tri)]
        fill = band[:len(band) // 2] if a.slab and a.closed_gable else []
        return out + ([(Part.GABLE, fill)] if fill else []) + [(Part.ROOF, band)]
    xs = [at(p)[0] for p in a.footprint]
    zs = [z for _, z in a.profile]
    return out + [(Part.ROOF, _rect(min(xs), min(zs), max(xs), max(zs)))]


def _side(a: Awning, at: roof.PlanToView) -> list[tuple[Part, Polygon]]:
    """Сбоку столбы стоят на одной линии вдоль взгляда."""
    out = _decks_view(a, at, low_first=True)
    if a.posts:
        out += _members_view([m for m in a.columns
                              if m.part in (Part.POST, Part.POST_LIGHT, Part.POST_STONE,
                                            Part.METAL)], at)
    return out


def _side_profile(a: Awning, at: roof.PlanToView, sign: float,
                  cover: list[Polygon] | None) -> Polygon:
    """Боковой силуэт вместе с продолжением за стену до ската, как в 3D."""
    x = at(a.left)[0]
    if not a.outward:
        return [(x + d * sign, z) for d, z in a.profile]
    if a.faces:
        # У вальмы передний скат опускается к наружному краю.
        thick = a.profile[-1][1] - a.profile[0][1]
        points = [(at((px, py))[0], z + dz) for face in a.faces
                  for px, py, z in face for dz in (0.0, thick)]
        if cover and a.reach < -EPS:
            # На углу конёк вальмы в 3D встречает ребро дома раньше, чем на виде
            # достигает силуэта. Доводим его до первого пересечения на той же высоте.
            z = max(y for _, y in points)
            ray = shapely.LineString([(x, z), (x - sign * roof.FAR, z)])
            hits = [ray.intersection(shapely.Polygon(p)) for p in cover]
            if any(not hit.is_empty for hit in hits):
                distance = min(shapely.Point(x, z).distance(h) for h in hits if not h.is_empty)
                points.append((x - sign * distance, z))
        return roof.polygons(shapely.MultiPoint(points).convex_hull)[0]
    zs = [z for _, z in a.profile]
    edge = sorted((x + a.reach * sign, x + a.depth * sign))
    return _rect(edge[0], min(zs), edge[1], max(zs))


def _visible_profile(profile: Polygon, wall: Point, cover: list[Polygon] | None,
                     view_plan: tuple[float, Polygon]) -> list[Polygon]:
    """Снаружи видимость задают ближние стены. За стеной виден только верх навеса
    над силуэтом дома: полосы видимости по плану срезали бы его до бесконечности."""
    x, sign = wall
    if all((px - x) * sign >= -EPS for px, _ in profile):
        return roof.visible_strips(profile, *view_plan)
    shape = shapely.Polygon(profile)
    outside = shapely.box(min(x, sign * roof.FAR), -roof.FAR, max(x, sign * roof.FAR), roof.FAR)
    visible = [shapely.Polygon(q) for p in roof.polygons(shape.intersection(outside))
               for q in roof.visible_strips(p, *view_plan)]
    if cover:
        shadow = shapely.union_all([
            shapely.Polygon([a, b, (b[0], -roof.FAR), (a[0], -roof.FAR)])
            for ring in cover for a, b in pairwise([*ring, ring[0]]) if a[0] != b[0]])
        visible.append(shape.difference(outside).difference(shadow))
    return roof.polygons(shapely.union_all(visible))


def _decks_view(a: Awning, at: roof.PlanToView, low_first: bool) -> list[tuple[Part, Polygon]]:
    """Настил, боковые стенки, ограждения и ступени на виде: полоса от низа до верха между крайними
    x углов — спереди ширина, сбоку глубина. Ступени от земли: спереди нижние рисуются позже
    (виден подступёнок), сбоку длинные нижние — раньше (виден профиль) — `low_first`."""
    out = []
    for kind, blocks in ((Part.DECK, a.decks), (Part.WING, a.wing_walls),
                         (Part.STEP, sorted(a.stairs, key=lambda d: d.z1, reverse=not low_first))):
        for d in blocks:
            xs = [at(p)[0] for p in d.ring]
            out.append((kind, _rect(min(xs), d.z0, max(xs), d.z1)))
    out += _members_view(a.rails, at)
    return out


def _rect(x0: float, y0: float, x1: float, y1: float) -> Polygon:
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
