"""Запрет при генерации (gf#132): окно модели не заходит в запретную зону стены, на вход, на уже
поставленные проёмы и за край стены (`generation: Окна вне запретных зон`).

Окно пишется токенами `cls:window x y w h …` (train/tokens.py), числа — шаги сетки. Страж читает
ответ по токену и, когда модель пишет x или w окна, оставляет ей только числа, дающие годное
окно: остальным токенам сэмплер ставит логиты −∞. Занятые отрезки стены — запретные зоны и проёмы
условия (вход) на первом этаже — у верхних этажей плана нет (`evaluation: Запретные зоны — по плану
этажа`) — и проёмы, уже поставленные моделью на этом этаже стены.

Этаж модель пишет после рамки, поэтому он берётся из y — второго числа рамки, до w: x годен, если
окно помещается хотя бы на одном этаже, y — только на этаже, где x годен, w — по занятым отрезкам
этажа, куда попал y (`docs/decisions.md`, 21.10). Окно второго этажа над окном первого не запрещено.

Место окну модели страж выбирает в обоих режимах: в «окна из плана» проёмы плана первого этажа —
занятые отрезки, своё окно модель туда не ставит (налезало на широкое окно плана GenPlan, gf#197).
Так же — своей двери: модель ставила вторую дверь поверх двери плана (реальный тест, gf#213).
В «окна из плана» первый этаж закрыт для своих проёмов целиком — их задаёт план; места своему
проёму на стене нет — его не начать (gf#250).

Окно пишется не шириной и высотой, а номером типоразмера дома из начала ответа (`<types>`, gf#212):
страж оставляет типоразмеры, с которыми окно встаёт на свободное место и под карниз, а x — где
помещается самый узкий типоразмер дома. Признаки выводимых элементов (`trim:`) — только у своего
класса проёма и только тех видов, что есть у дома.

В обоих режимах (gf#197): рамка любого элемента — в пределах стены и не выше карниза; проём плана
(в «окна из плана» — окна и двери, в глухом — вход) модель пишет числами условия: очередной
элемент его класса — в x и ширину проёма, на первом этаже, с `fix:x_m fix:w_m`; стену не
закончить, пока проёмы плана не поставлены. Иначе на реальных домах элементы выходили за стену на
метры, а проём плана пропадал или смещался (0 годных из 20, `docs/metrics-results.md`, 25.10).

Правила свода фасада с `use = ["guard"]` (config/guidelines.toml, gf#213) — нормы стража (Norms):
окно модели — не ближе нормы к углу стены и к проёмам своего этажа (простенок), верх окна — на
линии верха окон своего этажа стены (у окна — выбором типоразмера), дверь — не ниже нормы
(door_height, gf#242). Число типоразмеров окон (window_types) держит формат ответа (gf#212): в
заголовке `<types>` их не больше, чем допускает правило. Норму, которую на стене не выполнить,
страж не держит: годного нет — как без неё.

Геометрический брак листа (gf#242; валидатор проверяет то же): карниз не заходит на проём —
проём под карнизом ниже его низа, карниз над проёмами выше их верха; цоколь, основная зона и
пояс — во всю длину стены, цоколь — от земли, основная — до карниза от земли или от верха цоколя,
и стена не кончается без основной зоны; акцент упирается по ширине или по высоте в край стены,
отметку, проём или край зоны во всю длину (`validate.anchored`).
"""

import math
from bisect import bisect_right
from collections.abc import Iterator
from enum import Enum, auto
from functools import partial
from typing import NamedTuple

import shapely

from genfacade import roof, window_shape
from genfacade.config import Config, Tokens, param_number
from genfacade.derive import OWNER, TRIM_OF
from genfacade.schema import (
    DOOR_CLASSES,
    DOOR_KINDS,
    EPS,
    ElementClass,
    FacadeSheet,
    FixedField,
    GuidelineCheck,
    GuidelineUse,
    HouseTrim,
    Mode,
    Opening,
    PaletteRole,
    Trim,
    VariantKind,
    ZoneRole,
)
from genfacade.snap import PLAN_CLASS
from genfacade.train import tokens
from genfacade.train.tokens import PREFIX, Mark
from genfacade.validate import FULL_LENGTH, OPENINGS  # как у валидатора

X, Y, W, H = 0, 1, 2, 3  # места чисел рамки x y w h


Span = tuple[int, int]
Box = tuple[ElementClass, int, int, int, int]  # класс и рамка x y w h поставленного элемента
FIX_ORDER = (FixedField.X, FixedField.W)  # заданные поля проёма плана — в этом порядке (`tokens`)


class Planned(NamedTuple):
    """Проём плана в условии стены: класс его элемента, x и ширина в шагах (`tokens._side`)."""

    cls: ElementClass
    x: int
    w: int


class Wall(NamedTuple):
    """Стена в шагах сетки: длина, занятые условием отрезки [a, b) — на всех этажах (busy) и
    только на первом (ground), — низ каждого этажа выше первого (floors), карниз (height; 0 —
    без предела), проёмы плана в порядке условия (plan) и их отрезки на первом этаже (given) —
    от них считается простенок."""

    length: int
    busy: list[Span]
    ground: list[Span] = []
    floors: tuple[int, ...] = ()
    height: int = 0
    plan: tuple[Planned, ...] = ()
    given: list[Span] = []
    sealed: bool = False  # первый этаж — только проёмы плана («окна из плана»)
    # Фронтон (gf#321): где может стоять окно — стена с фронтоном без полосы отступа от ската, в
    # шагах сетки; низ окна этажа под скатом (attic) и верх стены (top). Нет фронтона — None, 0, 0.
    room: shapely.Geometry | None = None
    attic: int = 0
    top: int = 0
    # Окно вида `slope` (gf#319): рамка может выйти за скат, если внутри места — не меньше этой доли
    # (`checks.slope_share`); 0 — окон по скату нет.
    slope_share: float = 0

    def floor(self, y: int) -> int:
        """Этаж по высоте низа элемента: 1 — ниже низа второго этажа (и цоколь тоже); на стене с
        фронтоном низ не ниже attic — этаж под скатом, floors + 1."""
        if self.attic and y >= self.attic:
            return len(self.floors) + 2
        return 1 + bisect_right(self.floors, y)

    def under_roof(self, floor: int) -> bool:
        """Этаж под скатом — окна во фронтоне."""
        return bool(self.attic) and floor == len(self.floors) + 2

    def fits(self, x: int, y: int, w: int, h: int) -> bool:
        """Рамка окна этажа под скатом — в стене с фронтоном, с отступом от ската."""
        return self.room is not None and self.room.contains(shapely.box(x, y, x + w, y + h))

    def reaches(self, x: int, y: int, w: int, h: int) -> bool:
        """Рамка окна во фронтоне либо целиком в месте (`fits`), либо выходит за скат, но внутри не
        меньше `slope_share` рамки — тогда окно обязано быть вида `slope` (gf#319)."""
        if self.fits(x, y, w, h):
            return True
        if self.room is None or not self.slope_share:
            return False
        return window_shape.reach(self.room, x, y, w, h) >= self.slope_share

    def taken(self, floor: int, placed: list[tuple[Span, int]]) -> list[Span]:
        """Занятое на этаже: условие и проёмы, уже поставленные моделью на этом этаже. Первый
        этаж закрытой стены занят целиком: своё окно модели там — лишнее окно, которого у дома нет
        (реальный тест: 73 своих окна первого этажа на 106 стенах, gf#250)."""
        own = [span for span, at in placed if at == floor]
        ground = self.ground + ([(0, self.length)] if self.sealed else [])
        return self.busy + (ground if floor == 1 else []) + own

    def openings(self, floor: int, placed: list[tuple[Span, int]]) -> list[Span]:
        """Проёмы этажа: плана (только первый этаж) и уже поставленные моделью."""
        return (self.given if floor == 1 else []) + [span for span, at in placed if at == floor]


class Norms(NamedTuple):
    """Числа стража в шагах сетки: самое узкое окно корпуса — x, за которым оно не помещается,
    не годен; правила свода (gf#213): отступ окна модели от угла, простенок, допуск линии верха
    окон этажа (None — правило выключено). Типоразмеры окон (window_types) держит формат ответа:
    у дома их не больше, чем допускает правило, окно — одного из них (gf#212)."""

    narrowest: int
    corner: int = 0
    pier: int = 0
    head: int | None = None
    door: int = 0  # самая низкая дверь (door_height, gf#242); 0 — правило выключено
    lowest: int = 0  # самое низкое окно корпуса — низ типоразмера (gf#250); 0 — без предела
    # при низком этаже дверь может быть ниже `door`: не ниже этой доли высоты этажа (gf#413);
    # 0 — нет
    door_share: float = 0
    # ячейка стекла окна не уже и не ниже (checks.pane_min_*_m, gf#413); 0 — без предела
    cell_w: int = 0
    cell_h: int = 0


class Vocab:
    """Номера токенов словаря по их месту в грамматике ответа: числа, классы элементов, роли
    зон, поля элемента и служебные токены."""

    def __init__(self, words: list[str]):
        self.number = {i: int(w) for i, w in enumerate(words) if w.isdigit()}
        self.token = {n: i for i, n in self.number.items()}
        self.cls = {i: ElementClass(w.split(":", 1)[1]) for i, w in enumerate(words)
                    if w.startswith(f"{PREFIX[ElementClass]}:")}
        self.zone, self.fixed = (
            {i for i, w in enumerate(words) if w.startswith(f"{PREFIX[enum]}:")}
            for enum in (ZoneRole, FixedField))
        self.role = {i: ZoneRole(words[i].split(":", 1)[1]) for i in self.zone}
        self.material = {i: PaletteRole(w.split(":", 1)[1]) for i, w in enumerate(words)
                         if w.startswith(f"{PREFIX[PaletteRole]}:")}
        self.variant = {i: VariantKind(w.split(":", 1)[1]) for i, w in enumerate(words)
                        if w.startswith(f"{PREFIX[VariantKind]}:")}
        self.fix = {FixedField(w.split(":", 1)[1]): i for i, w in enumerate(words)
                    if w.startswith(f"{PREFIX[FixedField]}:")}
        self.trim = {i: Trim(w.split(":", 1)[1]) for i, w in enumerate(words)
                     if w.startswith(f"{PREFIX[Trim]}:")}
        self.sizes = {i: int(w.split(":", 1)[1]) for i, w in enumerate(words)
                      if w.startswith(f"{tokens.SIZE}:")}  # номер токена → номер типоразмера
        self.types = words.index(Mark.TYPES)
        self.wall, self.end = words.index(Mark.WALL), words.index(Mark.END)
        self.floor, self.parent = words.index(Mark.FLOOR), words.index(Mark.PARENT)
        self.size = len(words)


class Need(Enum):
    """Что ответ обязан написать следующим (`tokens.decode`)."""

    NUMBER = auto()
    POSITIVE = auto()  # ширина, высота, число точек зоны
    MATERIAL = auto()
    POINTS = auto()    # число точек зоны: за ним — по два числа на точку
    TYPES = auto()     # число типоразмеров окон: за ним — по два числа на типоразмер
    SIZE = auto()      # номер типоразмера окна


# Необязательные поля элемента после рамки — в этом порядке (`tokens._element`): этаж, вид,
# материал, родитель, признаки выводимых элементов (`trim:`, в порядке Trim); заданные поля
# (`fix:`) — последними, сколько угодно.
FLOOR_FIELD, VARIANT_FIELD, MATERIAL_FIELD, PARENT_FIELD = range(4)
TRIM_FIELD = {t: PARENT_FIELD + 1 + k for k, t in enumerate(Trim)}
FIXED_FIELD = PARENT_FIELD + 1 + len(Trim)
BOX = [Need.NUMBER, Need.NUMBER, Need.POSITIVE, Need.POSITIVE]
WINDOW_BOX = [Need.NUMBER, Need.NUMBER, Need.SIZE]  # окно — x y и типоразмер дома
# Зона корпуса — прямоугольник: (x0 y0) (x1 y0) (x1 y1) (x0 y1). Правило на каждое число точек:
# «*» — любое на стене, «>» k — больше k-го числа, «=» k — равно k-му.
ZONE_RECT = (("*", 0), ("*", 0), (">", 0), ("=", 1), ("=", 2), (">", 1), ("=", 0), ("=", 5))


MAX_ACCENTS = 2  # бюджет акцентных зон на одну стену (gf#617, gf#776: не плодить лоскутки)


class Grammar:
    """Грамматика ответа: какие токены годны следующими, чтобы `tokens.decode` его разобрал.
    Без неё модель, сбитая непривычным местом, пишет токен условия (`<house>`, `kind:`), поле
    элемента не по порядку или лишнее число точки зоны — и ответ не разбирается (gf#177)."""

    def __init__(self, vocab: Vocab, walls: int):
        self.vocab, self.walls = vocab, walls
        self.at = -1                      # номер стены
        self.need: list[Need] = []
        self.cls: ElementClass | None = None
        self.field: int | None = None     # последнее поле элемента; None — не в элементе
        self.accents = 0
        self.zones = False                # зоны стены начались — элементов больше нет
        self.done = False
        self.header = False               # `<types>` написан
        self.sizes: list[tuple[int, int]] = []  # типоразмеры окон дома, ширина и высота в шагах
        self.numbers: list[int] = []      # числа типоразмеров, пока они пишутся

    def step(self, token: int) -> None:
        v = self.vocab
        if self.need:
            self._number(token)
            return
        fields = {v.floor: (FLOOR_FIELD, [Need.NUMBER]), v.parent: (PARENT_FIELD, [Need.NUMBER])}
        if token in fields:
            self.field, self.need = fields[token][0], list(fields[token][1])
        elif token in v.variant:
            self.field, self.need = VARIANT_FIELD, [Need.POSITIVE, Need.POSITIVE]
        elif token in v.material:
            self.field = MATERIAL_FIELD
        elif token in v.fixed:
            self.field = FIXED_FIELD
        elif token in v.trim:
            self.field = TRIM_FIELD[v.trim[token]]
        else:
            self._part(token)
        self.done = token == v.end

    def _number(self, token: int) -> None:
        """Токен, которого ждали: число или материал; за числом точек и типоразмеров — их числа."""
        v = self.vocab
        need = self.need.pop(0)
        if need is Need.POINTS:
            self.need = [Need.NUMBER] * 2 * v.number.get(token, 0)
        elif need is Need.TYPES:
            self.need = [Need.POSITIVE] * 2 * v.number.get(token, 0)
        elif self.at < 0:
            self._size_number(v.number.get(token, 0))

    def _part(self, token: int) -> None:
        """Начало элемента, зоны, стены или типоразмеров."""
        v = self.vocab
        if token in v.cls:
            self.cls, self.field = v.cls[token], -1
            self.need = list(WINDOW_BOX if self.cls is ElementClass.WINDOW else BOX)
        elif token in v.zone:
            self.accents += int(v.role[token] is ZoneRole.ACCENT)
            self.field, self.zones, self.need = None, True, [Need.MATERIAL, Need.POINTS]
        elif token == v.wall:
            self.accents = 0
            self.at, self.field, self.zones = self.at + 1, None, False
        elif token == v.types:
            self.header, self.need = True, [Need.TYPES]

    def _size_number(self, n: int) -> None:
        self.numbers.append(n)
        if len(self.numbers) == 2:
            self.sizes.append((self.numbers[0], self.numbers[1]))
            self.numbers = []

    def allowed(self) -> set[int] | None:
        """Годные следующими токены; None — ответ кончился, запрещать нечего."""
        v = self.vocab
        if self.done:
            return None
        if self.need:
            need = self.need[0]
            if need is Need.MATERIAL:
                return set(v.material)
            if need is Need.TYPES:  # типоразмеров — не больше, чем номеров у словаря
                return {i for i, n in v.number.items() if n <= len(v.sizes)}
            if need is Need.SIZE:
                return {i for i, k in v.sizes.items() if k < len(self.sizes)}
            return {i for i, n in v.number.items() if n > 0 or need is Need.NUMBER}
        if self.at < 0:
            return {v.wall} if self.header else {v.types}
        return self._fields() | self._next()

    def _fields(self) -> set[int]:
        """Поля элемента, которые ещё можно написать после уже написанных."""
        if self.field is None:
            return set()
        v, f = self.vocab, self.field
        door = self.cls is ElementClass.DOOR  # виды двери — только у двери (`schema.Element`)
        kinds = {i for i, k in v.variant.items() if (k in DOOR_KINDS) == door}
        # признак — только у своего класса проёма (derive.OWNER)
        trims = [({i}, TRIM_FIELD[t]) for i, t in v.trim.items() if OWNER[t] is self.cls]
        order = [({v.floor}, FLOOR_FIELD), (kinds, VARIANT_FIELD),
                 (v.material, MATERIAL_FIELD), ({v.parent}, PARENT_FIELD), *trims]
        return set(v.fixed).union(*(ids for ids, at in order if f < at))

    def _next(self) -> set[int]:
        """Начало следующего элемента, зоны, стены или конец ответа."""
        v = self.vocab
        last = self.at >= self.walls - 1
        # выводимые классы — не элементы ответа, а признаки проёма (gf#212); окна — если у дома
        # есть типоразмеры
        own = {i for i, c in v.cls.items() if c not in TRIM_OF
               and (c is not ElementClass.WINDOW or self.sizes)}
        zones = {i for i in v.zone
                 if self.accents < MAX_ACCENTS or v.role[i] is not ZoneRole.ACCENT}
        return ({v.end} if last else {v.wall}) | zones | (set() if self.zones else own)


class House(NamedTuple):
    """Что стражу известно о доме из условия: роли палитры и виды выводимых элементов."""

    palette: set[PaletteRole]
    trim: HouseTrim = HouseTrim()


class WallGeometry:
    """Страж одного ответа: грамматика, рамка в пределах стены, проёмы плана по условию и место
    окна модели на стене."""

    def __init__(self, walls: list[Wall], vocab: Vocab, norms: Norms,
                 house: House | None = None):
        # house — материал элемента и зоны только из палитры дома, признаки выводимых элементов —
        # только видов, что у дома есть (None — любые)
        self.walls, self.vocab, self.norms = walls, vocab, norms
        self.narrowest = norms.narrowest
        self.foreign = {i for i, r in vocab.material.items() if house is not None
                        and r not in house.palette}
        self.foreign |= {i for i, t in vocab.trim.items() if house is not None
                         and not house.trim.has(t)}
        self.grammar = Grammar(vocab, len(walls))
        self.at = -1                      # номер стены; до первого `<wall>` — ещё не стена
        self.placed: list[tuple[Span, int]] = []  # отрезок проёма и его этаж
        self.pending: list[Planned] = []  # проёмы плана стены, ещё не поставленные
        self.current: Planned | None = None  # элемент, который пишется, — этот проём плана
        self.fixes = 0                    # сколько полей `fix:` у него уже написано
        self.index = -1                   # номер элемента в стене, который пишется
        self.point = -1                   # чисел точек зоны уже написано; −1 — не в точках
        self.corners: list[int] = []      # числа точек зоны, что пишется
        self.cls: ElementClass | None = None
        self.box: list[int] = []
        self.tops: dict[int, list[int]] = {}         # верх окон стены по этажам
        self.boxes: list[Box] = []        # поставленные элементы стены — для карниза и зон
        self.role: ZoneRole | None = None  # зона, что пишется
        self.levels: list[int] = []       # низ и верх зон стены во всю длину — опоры акцента
        self.plinths: list[int] = []      # верх цоколя стены — откуда может начаться основная
        self.main = False                 # основная зона стены написана

    def step(self, token: int) -> None:
        if self.grammar.done:  # в пачке ответ кончился, а соседние ещё пишутся — дальше мусор
            return
        v = self.vocab
        in_box = self._in_box()
        in_points = (self.grammar.zones and self.grammar.need[:1] == [Need.NUMBER]
                     and self.point >= 0)
        counted = self.grammar.need[:1] == [Need.POINTS]
        self.grammar.step(token)
        self.point = self.point + 1 if in_points else 0 if counted else -1
        if in_points:
            self.corners.append(v.number.get(token, 0))
            self._zone_done()
        elif counted:
            self.corners = []
        if token == v.wall:
            self.at, self.placed, self.cls, self.index = self.at + 1, [], None, -1
            self.tops, self.boxes, self.levels, self.plinths, self.main = {}, [], [], [], False
            self.pending = list(self.walls[self.at].plan) if self.at < len(self.walls) else []
        elif token in v.cls:
            self.cls, self.box, self.current, self.fixes = v.cls[token], [], None, 0
            self.index += 1
        elif in_box and token in v.number:
            self._number(v.number[token])
        elif in_box and token in v.sizes:
            self._size(v.sizes[token])
        elif token in v.fixed:
            self.fixes += 1
        elif token in v.zone:
            self.cls, self.role = None, v.role[token]
            self.main = self.main or self.role is ZoneRole.MAIN

    def _zone_done(self) -> None:
        """Зона во всю длину написана: её низ и верх — опоры акцента, верх цоколя — основной."""
        c = self.corners
        if len(c) == len(ZONE_RECT) and self.role in FULL_LENGTH:
            self.levels += [c[1], c[5]]
            if self.role is ZoneRole.PLINTH:
                self.plinths.append(c[5])

    def _number(self, n: int) -> None:
        self.box.append(n)
        if len(self.box) == X + 1 and (head := self._head()) is not None and n == head.x:
            self.current = head
            self.pending.remove(head)
        if len(self.box) == W + 1 and self.cls in OPENINGS:
            floor = self.walls[self.at].floor(self.box[Y])
            self.placed.append(((self.box[X], self.box[X] + self.box[W]), floor))
        if len(self.box) == H + 1 and self.cls is not None:
            x, y, w, h = self.box
            self.boxes.append((self.cls, x, y, w, h))

    def _size(self, k: int) -> None:
        """Типоразмер окна: отрезок окна на этаже занят; у окна плана ширина — плана."""
        sizes = self.grammar.sizes
        w, h = sizes[k] if k < len(sizes) else (0, 0)
        w = self.current.w if self.current is not None else w
        floor = self.walls[self.at].floor(self.box[Y])
        self.placed.append(((self.box[X], self.box[X] + w), floor))
        self.tops.setdefault(floor, []).append(self.box[Y] + h)
        self.boxes.append((ElementClass.WINDOW, self.box[X], self.box[Y], w, h))
        self.box.append(k)  # рамка окна закончена: x y и типоразмер

    def _in_box(self) -> bool:
        size = len(WINDOW_BOX if self.cls is ElementClass.WINDOW else BOX)
        return (self.cls is not None and len(self.box) < size and bool(self.grammar.need)
                and 0 <= self.at < len(self.walls))

    def _head(self) -> Planned | None:
        """Очередной непоставленный проём плана класса того элемента, что пишется."""
        return next((p for p in self.pending if p.cls is self.cls), None)

    def banned(self) -> list[int]:
        """Номера токенов, запрещённых следующим: всё, чего не ждёт грамматика ответа. В рамке —
        ещё и числа, при которых элемент выходит за стену или карниз, проём плана — не по
        условию, окно в глухом режиме не встаёт на стену; годных нет — только грамматика, брак
        поймает валидатор. После рамки проёма плана — его поля `fix:`; стена не кончается, пока
        её проёмы плана не поставлены."""
        allowed = self.grammar.allowed()
        if allowed is None:
            return []
        keep = allowed.copy()
        if self._in_box() and self.grammar.need[:1] == [Need.SIZE]:
            keep &= self._sizes() or keep  # годного типоразмера нет — грамматика, брак — валидатору
        elif self._in_box():
            if numbers := self._box_numbers():
                keep = {self.vocab.token[n] for n in numbers}
        elif self.point >= 0 and self.grammar.need and 0 <= self.at < len(self.walls):
            keep &= self._point_numbers()
        elif self.grammar.need[:1] == [Need.POINTS]:
            keep &= {self.vocab.token[len(ZONE_RECT) // 2]}  # зона — прямоугольник, 4 точки
        elif self.grammar.need[:1] == [Need.TYPES] and self._plan_windows():
            # окна плана ставятся типоразмером дома: без типоразмеров окно плана не поставить,
            # и стена с ним не кончается (необученная модель писала «<types> 0», gf#212)
            keep -= {self.vocab.token[0]}
        elif self.grammar.need[:1] == [Need.POSITIVE] and self.at < 0:
            keep &= self._size_numbers()
        elif self._in_grid():
            keep &= self._cells()
        else:
            # материал не из палитры дома лист не примет (у реального дома палитра — main, gf#197)
            keep = (self._tail(keep) - self.foreign) or keep  # годного нет — грамматика
        keep = keep or allowed  # всё запрещено — сэмплеру не из чего выбрать
        return [i for i in range(self.vocab.size) if i not in keep]

    def _sizes(self) -> set[int]:
        """Типоразмеры, с которыми окно не выше карниза, а окно модели ещё и на стене, на
        свободном месте своего этажа, с отступом от угла и простенком (нормы gf#213; с ними места
        нет — без них); из них — с верхом на линии окон этажа, если такие есть."""
        wall, (x, y) = self.walls[self.at], self.box
        floor = wall.floor(y)
        width = {i: self.grammar.sizes[k][0] if self.current is None else self.current.w
                 for i, k in self.vocab.sizes.items() if k < len(self.grammar.sizes)}
        roof_floor = wall.under_roof(floor)  # окно во фронтоне — в стене с отступом от ската
        sizes = {i: self.grammar.sizes[k] for i, k in self.vocab.sizes.items()
                 if k < len(self.grammar.sizes) and (
                     wall.reaches(x, y, width[i], self.grammar.sizes[k][1]) if roof_floor
                     else not wall.height or y + self.grammar.sizes[k][1] <= wall.height)}
        sizes = {i: s for i, s in sizes.items()  # под карниз и не на проём (gf#242)
                 if self._under_cornice(x, width[i], y, s[1])
                 and self._clear_box(x, y, width[i], s[1])} or sizes

        def placed(strict: bool) -> set[int]:
            corner = self.norms.corner if strict else 0
            return {i for i, (w, _) in sizes.items() if self.current is not None or (
                corner <= x and x + w <= wall.length - corner
                and self._clear(x, w, floor, strict))}

        out = placed(strict=True) or placed(strict=False)
        tops = self._tops()
        lined = {i for i in out if tops is None or tops[0] <= y + sizes[i][1] <= tops[1]}
        return lined or out

    def _in_grid(self) -> bool:
        """Пишется деление окна — столбцы или ряды после вида (`var:kind cols rows`)."""
        return (self.grammar.need[:1] == [Need.POSITIVE] and self.grammar.field == VARIANT_FIELD
                and self.cls is ElementClass.WINDOW and bool(self.boxes)
                and 0 <= self.at < len(self.walls))

    def _cells(self) -> set[int]:
        """Столбцы (первое число) или ряды (второе) окна, при которых ячейка стекла не уже и не
        ниже нормы (gf#413): окно 0,74 м писали с сеткой 9 × 9, ячейка 0,08 м; одна ячейка годна
        всегда — сетки нет."""
        _, _, _, w, h = self.boxes[-1]
        cell, size = ((self.norms.cell_w, w) if len(self.grammar.need) == 2
                      else (self.norms.cell_h, h))
        limit = max(1, size // cell) if cell else None
        return {i for n, i in self.vocab.token.items() if n >= 1 and (limit is None or n <= limit)}

    def _size_numbers(self) -> set[int]:
        """Ширина типоразмера — не длиннее самой длинной стены, высота — не выше карниза: окно
        13,9 × 16 м необученной модели не встаёт ни на одну стену (gf#212). Снизу — самое узкое и
        самое низкое окно корпуса: типоразмеры 0,25 × 0,3 м, каких корпус не видел, модель писала с
        первой попытки — у половины домов реального теста окна ниже 0,6 м (gf#250)."""
        width = len(self.grammar.numbers) % 2 == 0
        top = max(w.length if width else w.height for w in self.walls) if self.walls else 0
        low = max(1, self.norms.narrowest if width else self.norms.lowest)
        return {i for n, i in self.vocab.token.items() if low <= n and (not top or n <= top)}

    def _plan_windows(self) -> bool:
        return any(p.cls is ElementClass.WINDOW for w in self.walls for p in w.plan)

    def _box_numbers(self) -> set[int]:
        wall, place = self.walls[self.at], len(self.box)
        allowed = self._bounds(wall, place)
        if (plan := self._plan(wall, place)) is not None:
            allowed &= plan
        planned = self.current is not None or (place == X and self._head() is not None)
        if self.cls is ElementClass.CORNICE and (over := self._over_openings(place)) is not None:
            return (allowed & over) or allowed  # места нет — брак поймает валидатор
        if self.cls not in OPENINGS:
            return allowed
        if not planned and (geometry := self._allowed()):
            # свой проём модели — на свободное место: проём плана уже занят; дверь — тоже: модель
            # ставила вторую дверь поверх двери плана (реальный тест, gf#213)
            allowed &= set(geometry)
        if self.cls not in OPENINGS:
            return allowed
        for rule in self._size_rules(place, planned):
            allowed = (allowed & rule) or allowed  # норму не выполнить — как без неё
        return allowed

    def _size_rules(self, place: int, planned: bool) -> Iterator[set[int]]:
        """Правила на рамку проёма x y w h, по старшинству: дверь не ниже нормы и встаёт под
        карниз стены (gf#242); верх — под карнизами над проёмом и на линии верха окон этажа. У окна
        высота — типоразмера, правила держит выбор типоразмера (`_sizes`)."""
        wall, numbers = self.walls[self.at], self.vocab.token
        # дверь — в своём этаже: модель ставила дверь плана на 2,35 м, и дверь нормы заходила
        # на окно второго этажа (реальный тест, gf#242)
        top = wall.floors[0] if wall.floors else wall.height
        door = self._door_min(top) if self.cls is ElementClass.DOOR else 0
        if place == Y and door and top:
            yield {y for y in numbers if y + door <= top}
        if place == Y and self.cls is ElementClass.WINDOW and wall.height and self.grammar.sizes:
            # окну — место хотя бы для самого низкого типоразмера: иначе годного нет, страж
            # пропускает любой, и попытки браковались «окно выходит за силуэт» (gf#242)
            low = min(h for _, h in self.grammar.sizes)
            yield {y for y in numbers if y + low <= wall.height
                   or (wall.under_roof(wall.floor(y)) and y + low <= wall.top)}
        if place != H:
            return
        x, y, w = self.box
        if door:
            yield {h for h in numbers if h >= door}
            yield {h for h in numbers if not top or y + h <= top}
        yield {h for h in numbers
               if self._under_cornice(x, w, y, h) and self._clear_box(x, y, w, h)}
        if tops := self._tops():
            low, high = tops
            yield {h for h in numbers if low <= y + h <= high}

    def _door_min(self, top: int) -> int:
        """Самая низкая дверь стены в шагах: норма, а при низком этаже — доля его высоты (gf#413:
        карниз 1,73 м, норма 1,8 м не выполнима). Высота — до карниза или до низа второго этажа
        (с цоколем): страж не мягче валидатора."""
        door = self.norms.door
        if not door or not top or not self.norms.door_share:
            return door
        return min(door, math.ceil(self.norms.door_share * top - EPS))

    def _under_cornice(self, x: int, w: int, y: int, h: int) -> bool:
        """Проём x y w h не заходит на карнизы, уже поставленные на стене."""
        return all(y + h <= cy or y >= cy + ch for c, cx, cy, cw, ch in self.boxes
                   if c is ElementClass.CORNICE and x < cx + cw and x + w > cx)

    def _clear_box(self, x: int, y: int, w: int, h: int) -> bool:
        """Проём x y w h не заходит на проёмы, уже поставленные на стене, — и другого этажа:
        занятые отрезки этажа этого не держат, попытки браковались «проёмы пересекаются»
        (реальный тест, gf#242)."""
        return not any(x < ox + ow and x + w > ox and y < oy + oh and y + h > oy
                       for c, ox, oy, ow, oh in self.boxes if c in OPENINGS)

    def _over_openings(self, place: int) -> set[int] | None:
        """Числа рамки карниза, при которых он не заходит на поставленные проёмы стены: низ — не
        в высоте проёма под x, ширина — не на проём, в высоте которого низ карниза, высота — до
        низа проёма над ним; None — запрещать нечего."""
        ops = [b[1:] for b in self.boxes if b[0] in OPENINGS]
        numbers, box = self.vocab.token, self.box
        if place == Y:
            return {n for n in numbers if not any(oy <= n < oy + oh for ox, oy, ow, oh in ops
                                                  if ox <= box[X] < ox + ow)}
        if place == W:
            return {n for n in numbers if not any(
                box[X] < ox + ow and box[X] + n > ox and oy <= box[Y] < oy + oh
                for ox, oy, ow, oh in ops)}
        if place == H:
            x, y, w = box
            return {n for n in numbers if all(y + n <= oy or oy + oh <= y for ox, oy, ow, oh in ops
                                              if x < ox + ow and x + w > ox)}
        return None

    def _tops(self) -> tuple[int, int] | None:
        """Где может быть верх проёма этажа по линии верха окон (window_head_line); None — окон
        на этаже ещё нет или правило выключено."""
        n = self.norms
        tops = self.tops.get(self.walls[self.at].floor(self.box[Y]))
        if n.head is None or not tops:
            return None
        return max(tops) - n.head, min(tops) + n.head

    def _bounds(self, wall: Wall, place: int) -> set[int]:
        """Рамка в пределах стены по длине и, если карниз известен, по высоте."""
        numbers = self.vocab.token
        if place in (X, W):
            start = 0 if place == X else self.box[X]
            return {n for n in numbers if (n > 0 or place == X) and start + n <= wall.length
                    and (place == W or n < wall.length)}
        start = 0 if place == Y else self.box[Y]
        # окно на стене с фронтоном — до её верха: место во фронтоне держит выбор типоразмера
        height = wall.top if wall.top and self.cls is ElementClass.WINDOW else wall.height
        return {n for n in numbers if (n > 0 or place == Y) and (not height or (
            start + n <= height and (place == H or n < height)))}

    def _plan(self, wall: Wall, place: int) -> set[int] | None:
        """Числа проёма плана: x — очередного проёма класса, y — первый этаж, w — его ширина."""
        if place == X:
            head = self._head()
            return None if head is None else {head.x}
        if self.current is None or place == H:
            return None
        if place == W:
            return {self.current.w}
        # первый этаж — ниже второго, а у одноэтажного дома с фронтоном — ниже этажа под скатом:
        # проём плана выше стал бы окном во фронтоне, а валидатор ищет его на первом этаже (gf#321)
        top = wall.floors[0] if wall.floors else wall.attic
        return {n for n in self.vocab.token if n < top} if top else None

    def _point_numbers(self) -> set[int]:
        """Точка зоны — на стене (x до длины, y до карниза) и угол прямоугольника, как все зоны
        корпуса: зоны модели торчали за стену треугольниками на метры (реальные дома, gf#197)."""
        wall, v = self.walls[self.at], self.vocab
        top = wall.length if self.point % 2 == 0 else wall.height or max(v.token)
        if self.point >= len(ZONE_RECT):
            return {i for n, i in v.token.items() if n <= top}
        rule, c = ZONE_RECT[self.point], self.corners
        if rule[0] == "=":
            return {v.token[c[rule[1]]]}
        if rule[0] == "*":  # левый нижний угол — не на краю: правее и выше нужно место
            out = {n for n in v.token if n < top}
        else:
            out = {n for n in v.token if c[rule[1]] < n <= top}
        edges = self._zone_edges(wall)
        return {v.token[n] for n in ((out & edges) if edges is not None else out) or out}

    def _zone_edges(self, wall: Wall) -> set[int] | None:
        """Край зоны без обрыва (gf#242), по номеру числа точек (ZONE_RECT: 0 — x0, 1 — y0, 2 — x1,
        5 — y1): у зоны во всю длину — края стены, цоколь от земли, основная — до карниза от земли
        или от верха цоколя; акцент упирается в опоры по ширине или по высоте. None — любой."""
        p, c = self.point, self.corners
        if self.role in FULL_LENGTH:
            main = self.role is ZoneRole.MAIN
            low = {0, *self.plinths} if main else {0} if self.role is ZoneRole.PLINTH else None
            high = {wall.height} if main and wall.height else None
            return {0: {0}, 1: low, 2: {wall.length}, 5: high}.get(p)
        xs, ys = self._supports(wall)
        if p == 1 and c[0] not in xs:
            return ys  # левый край не на опоре — зона упирается по высоте
        if p == 2 and c[1] not in ys:
            return xs  # низ не на опоре — по ширине
        if p == 5 and not (c[0] in xs and c[2] in xs):
            return ys
        return None

    def _supports(self, wall: Wall) -> tuple[set[int], set[int]]:
        """Опоры акцента: края стены и проёмов по x; земля, отметки этажей, карниз, края проёмов
        и зон во всю длину по y — как у валидатора (`validate.supports`), с шагом сетки в обе
        стороны: край зоны генератора округлён от метров, а рамка окна — от типоразмера."""
        ops = [b[1:] for b in self.boxes if b[0] in OPENINGS]
        xs = {0, wall.length} | {x for x, _, _, _ in ops} | {x + w for x, _, w, _ in ops}
        ys = {0, wall.height, *wall.floors, *self.levels} | {y for _, y, _, _ in ops}
        ys |= {y + h for _, y, _, h in ops}
        return ({n + d for n in xs for d in (-1, 0, 1)}, {n + d for n in ys for d in (-1, 0, 1)})

    def _field_numbers(self) -> set[int]:
        """Этаж — из этажей дома (у проёма плана — первый); родитель — уже написанный элемент
        стены: иначе «родитель 28 — такого номера в стене нет» (реальный дом, gf#197)."""
        v = self.vocab
        if self.grammar.field == PARENT_FIELD:
            return {v.token[n] for n in range(max(self.index, 0)) if n in v.token}
        wall = self.walls[self.at]
        roofed = self.cls is ElementClass.WINDOW and self.box and wall.under_roof(
            wall.floor(self.box[Y]))
        if roofed:
            return {v.token[wall.floor(self.box[Y])]}  # окно во фронтоне — этажа под скатом
        top = 1 if self.current is not None else len(wall.floors) + 1
        # свой проём закрытой стены — выше первого этажа, как его рамка (Wall.taken)
        low = 2 if wall.sealed and self.current is None and self.cls in OPENINGS else 1
        return {v.token[n] for n in range(low, top + 1) if n in v.token}

    def _tail(self, keep: set[int]) -> set[int]:
        """После рамки: поля `fix:` — только у проёма плана и все по порядку; пока на стене есть
        непоставленные проёмы плана, следующий элемент — один из них, стена не кончается."""
        v = self.vocab
        if self.grammar.need and self.grammar.field in (FLOOR_FIELD, PARENT_FIELD):
            return keep & self._field_numbers()
        if self.current is not None and self.grammar.field == -1:
            return {v.floor}  # проём плана — на первом этаже (валидатор ищет его там)
        if (slope := self._slope_only()) is not None:
            return (keep & slope) or keep
        if self.grammar.field is not None and not self.grammar.need:
            keep = keep - set(v.fixed) - ({v.parent} if self.index <= 0 else set())
            if self.current is not None and self.fixes < len(FIX_ORDER):
                keep = (keep - set(v.cls) - set(v.zone) - {v.wall, v.end}) | {
                    v.fix[FIX_ORDER[self.fixes]]}
        if not self.main and self.grammar.zones and 0 <= self.at < len(self.walls):
            # стена без основной зоны — белая (gf#242); только среди зон: до них запрет конца
            # стены оставлял бы модели одни элементы — лишние проёмы вместо зоны
            keep = (keep - {v.wall, v.end}) or keep
        if self.pending:  # иначе модель обходит проём плана подоконниками и карнизами до конца окна
            classes = {p.cls for p in self.pending}
            keep = {i for i in keep if i not in v.cls or v.cls[i] in classes} - set(v.zone) - {
                v.wall, v.end}
        elif keep & set(v.cls) and 0 <= self.at < len(self.walls):
            keep = (keep - self._no_room()) or keep
        return keep

    def _slope_only(self) -> set[int] | None:
        """Рамка окна во фронтоне вышла за скат (gf#319) — дальше обязательно вид `slope`: после
        рамки и до вида годны этаж и сам вид, после этажа — только вид. Страж решает по префиксу
        записи (`... size floor N var:…`), а рамка уже написана: решение — после типоразмера, до
        вида. None — вид не обязателен."""
        g, v = self.grammar, self.vocab
        if (self.cls is not ElementClass.WINDOW or g.need or g.field not in (-1, FLOOR_FIELD)
                or self.current is not None or not self.boxes
                or not 0 <= self.at < len(self.walls)):
            return None
        wall = self.walls[self.at]
        _, x, y, w, h = self.boxes[-1]
        if not wall.under_roof(wall.floor(y)) or wall.fits(x, y, w, h):
            return None
        slope = {i for i, k in v.variant.items() if k is VariantKind.SLOPE}
        return slope | ({v.floor} if g.field == -1 else set()) if slope else None

    def _no_room(self) -> set[int]:
        """Начала своих проёмов, которым на стене нет места. Без этого модель писала окна и после
        того, как стена заполнилась: годного x нет — страж пускал любой, окна громоздились
        (сотни пересечений), брак отсеивал такие попытки, и проходили дома с окнами 0,3 м
        (реальный тест, gf#250). Своя дверь закрытой стены — тоже лишняя: двери задаёт план."""
        v, wall = self.vocab, self.walls[self.at]
        full = set(DOOR_CLASSES) if wall.sealed else set()
        if not any(self._fits(x) for x in range(wall.length - self._narrowest() + 1)):
            full |= set(OPENINGS)
        return {i for i, c in v.cls.items() if c in full}

    def _allowed(self) -> list[int]:
        """Годные числа рамки окна по занятым отрезкам стены, с отступом от угла и простенком;
        с ними места нет — без них. Высоту — пусто: её держат грамматика и предел карниза."""
        if len(self.box) == H:
            return []
        return self._place(strict=True) or self._place(strict=False)

    def _place(self, strict: bool) -> list[int]:
        numbers, place = list(self.vocab.token), len(self.box)
        wall = self.walls[self.at]
        corner = self.norms.corner if strict and self.cls is ElementClass.WINDOW else 0
        if place == X:
            # Окну нужно место: x, за которым до края или занятого отрезка уже самого узкого окна,
            # загоняет модель в ширину, какой она не видела, — и ответ ломается (gf#153: x 98 на
            # стене 109 шагов, ширина 4, дальше «ждали <wall>, пришло '32'»). Этажа ещё нет —
            # годен x, при котором окно помещается хотя бы на одном.
            return [n for n in numbers if corner <= n
                    and n + self._narrowest() <= wall.length - corner and self._fits(n, strict)]
        if place == Y:
            # x годен не на всех этажах — y только там, где годен: иначе у окна первого этажа
            # в запретной зоне нет годной ширины (план GenPlan, 9 из 20 браков, gf#155).
            fits = self._fits(self.box[X], strict)
            lowest = self._lowest()
            return [n for n in numbers if wall.floor(n) in fits and (
                not wall.under_roof(wall.floor(n))
                or wall.reaches(self.box[X], n, self._narrowest(), lowest))] if len(fits) <= len(
                wall.floors) or wall.attic else numbers
        x, floor = self.box[X], wall.floor(self.box[Y])
        return [n for n in numbers if 0 < n and x + n <= wall.length - corner
                and self._clear(x, n, floor, strict)]

    def _fits(self, x: int, strict: bool = False) -> set[int]:
        """Этажи, где на x помещается самое узкое окно; этаж под скатом — если оно встаёт во
        фронтон с отступом от ската хотя бы низом на attic (ниже фронтон шире)."""
        wall, narrow = self.walls[self.at], self._narrowest()
        out = {f for f in range(1, len(wall.floors) + 2) if self._clear(x, narrow, f, strict)}
        attic = len(wall.floors) + 2
        if wall.attic and self._clear(x, narrow, attic, strict) and wall.reaches(
                x, wall.attic, narrow, self._lowest()):
            out.add(attic)
        return out

    def _lowest(self) -> int:
        """Самый низкий типоразмер дома; пока их нет — самое низкое окно корпуса."""
        return min((h for _, h in self.grammar.sizes), default=max(1, self.norms.lowest))

    def _narrowest(self) -> int:
        """Самый узкий типоразмер дома; пока их нет — самое узкое окно корпуса."""
        return min((w for w, _ in self.grammar.sizes), default=self.narrowest)

    def _clear(self, x: int, w: int, floor: int, strict: bool) -> bool:
        """Окно x…x+w на этаже не заходит на занятое, а строго — и в простенок у проёмов."""
        wall, pier = self.walls[self.at], self.norms.pier if strict else 0
        return _free(x, w, wall.taken(floor, self.placed)) and _free(
            x - pier, w + 2 * pier, wall.openings(floor, self.placed))


def _free(x: int, w: int, busy: list[Span]) -> bool:
    return not any(x < b and x + w > a for a, b in busy)


def walls(bare: FacadeSheet, mode: Mode, cfg: Config) -> list[Wall]:
    """Стены дома в шагах сетки — как их видит модель в условии (`tokens.condition`)."""
    t = cfg.tokens
    floors = tuple(tokens.units(y, t) for y in bare.spec.floor_levels()[1:-1])
    height = tokens.units(bare.spec.eaves_m, t)
    out = []
    for f, above in zip(bare.facades, roof.gables(bare), strict=True):
        zones = [_outward(z.x0_m, z.x1_m, cfg) for z in f.side.forbidden]
        openings = [o for o in f.side.openings if tokens.given(o.kind, mode)]
        plan = tuple(_planned(o, t) for o in openings)
        # Проём плана занимает свои настоящие метры, а не числа условия: привязка (шаг 5) ставит
        # его ровно на план — окно модели впритык к окну плана 0,915–3,073 м, записанному
        # условием 0,90–3,05, заходило на него на 2,3 см (план GenPlan, gf#197, gf#213).
        given = [_outward(o.x_m, o.x_m + o.width_m, cfg) for o in openings]
        # зоны и проёмы плана — первого этажа: у верхних плана нет
        # в «окна из плана» проёмы первого этажа задаёт план (`generation: Режимы отличаются
        # входом`, «Торец без окон»): своих модель там не ставит
        out.append(Wall(tokens.units(f.side.length_m, t), [], zones + given, floors, height, plan,
                        given, mode is Mode.WITH_OPENINGS,
                        *_gable(f.side.length_m, above, bare, cfg)))
    return out


def _gable(length: float, above: list | None, bare: FacadeSheet,
           cfg: Config) -> tuple[shapely.Geometry | None, int, int, float]:
    """Фронтон стены в шагах сетки (gf#321): место окна под скатом, низ этажа под скатом, верх
    стены. Числа места — настоящие метры в шагах, без округления: страж не строже и не мягче
    валидатора."""
    if above is None:
        return None, 0, 0, 0
    grid, eaves, checks = cfg.tokens.grid_m, bare.spec.eaves_m, cfg.checks
    room = shapely.transform(roof.room(length, eaves, above, checks.slope_offset_m),
                             lambda c: c / grid)
    top = math.floor(max(y for _, y in above) / grid + EPS)
    return room, tokens.units(eaves - checks.attic_knee_m, cfg.tokens), top, checks.slope_share


def _planned(o: Opening, t: Tokens) -> Planned:
    """Проём плана теми же числами, что в условии (`tokens._side`)."""
    x = tokens.units(o.x_m, t)
    return Planned(PLAN_CLASS[o.kind], x, tokens.units(o.x_m + o.width_m, t) - x)


def _outward(x0: float, x1: float, cfg: Config) -> Span:
    """Отрезок стены на сетке — наружу, до узлов, которые его покрывают с допуском валидатора.
    Округление к ближнему узлу ужимало зону 1,930–2,006 м до 1,95–2,00 м: окно, кончающееся на
    1,95, страж пропускал, а валидатор браковал — заход 2 см (план GenPlan, gf#155)."""
    grid, eps = cfg.tokens.grid_m, cfg.checks.eps_m
    return math.floor((x0 + eps) / grid + EPS), math.ceil((x1 - eps) / grid - EPS)


def norms(cfg: Config) -> Norms:
    """Числа стража: самое узкое окно корпуса и правила свода с `use = ["guard"]` в шагах сетки."""
    mix = cfg.synthetic.sizes  # самое узкое окно — профилей, что в корпусе
    used = [mix.genplan] + ([mix.real] if mix.real_share > 0 else [])
    units = partial(tokens.units, cfg=cfg.tokens)
    on = {g.check: g.params for g in cfg.guidelines.guideline if GuidelineUse.GUARD in g.use}
    corner = param_number(on.get(GuidelineCheck.CORNER_DISTANCE, {}), "min", 0.0)
    pier = param_number(on.get(GuidelineCheck.PIER_MIN, {}), "min", 0.0)
    head = on.get(GuidelineCheck.HEAD_LINE)
    door = param_number(on.get(GuidelineCheck.DOOR_HEIGHT, {}), "min", 0.0)
    share = param_number(on.get(GuidelineCheck.DOOR_HEIGHT, {}), "floor_share", 0.0)
    windows = cfg.synthetic.facade.windows  # высоты окон корпуса (`synthetic.openings`)
    return Norms(units(min(p.window_width_m[0] for p in used)), units(corner), units(pier),
                 None if head is None else units(param_number(head, "tol_m")), units(door),
                 units(min(windows.heights_m + windows.narrow_heights_m)), share,
                 units(cfg.checks.pane_min_w_m), units(cfg.checks.pane_min_h_m))


def guard(bare: FacadeSheet, mode: Mode, vocab: Vocab, cfg: Config) -> WallGeometry | None:
    """Страж для ответа на этот дом в любом режиме: режимы различаются проёмами плана в условии.
    Включён ли запрет в конвейере — решает вызывающий (config/models.toml, `constrain`)."""
    palette = {PaletteRole(m.id) for m in bare.spec.materials if m.id in set(PaletteRole)}
    return WallGeometry(walls(bare, mode, cfg), vocab, norms(cfg), House(palette, bare.spec.trim))
