"""Два представления одной записи шага 4 (gf#162), без чтения целевого фасада.

И условие, и демонстрации переводятся из слов модели. Метры не округляются повторно.
Ответ JSON возвращается в тот же декодер и проверяется тем же валидатором.
"""

import json

from pydantic import BaseModel, ValidationError

from genfacade import llm
from genfacade.config import Config
from genfacade.models.step1_schema import DoorKind
from genfacade.schema import (
    ElementClass,
    FacadeSheet,
    FixedField,
    Mode,
    PaletteRole,
    Trim,
    VariantKind,
    WindowGrid,
    ZoneRole,
)
from genfacade.train import tokens
from genfacade.train.tokens import Mark, TokenError, tok


class _Element(BaseModel, extra="forbid", strict=True):
    cls: ElementClass
    x: int
    y: int
    size: int | None = None
    w: int | None = None
    h: int | None = None
    floor: int | None = None
    variant: tuple[VariantKind, int, int] | None = None
    material: PaletteRole | None = None
    parent: int | None = None
    trim: list[Trim] = []
    fixed: list[FixedField] = []

    def emit(self):
        yield from [tok(self.cls), str(self.x), str(self.y)]
        if self.cls is ElementClass.WINDOW:
            if self.size is None or self.w is not None or self.h is not None:
                raise TokenError("Окно задают через size")
            yield tokens.size_tok(self.size)
        else:
            if self.size is not None or self.w is None or self.h is None:
                raise TokenError("Элемент задают через w и h")
            yield from [str(self.w), str(self.h)]
        if self.floor is not None:
            yield from [Mark.FLOOR, str(self.floor)]
        if self.variant is not None:
            kind, cols, rows = self.variant
            yield from [tok(kind), str(cols), str(rows)]
        if self.material is not None:
            yield tok(self.material)
        if self.parent is not None:
            yield from [Mark.PARENT, str(self.parent)]
        yield from map(tok, self.trim)
        yield from map(tok, self.fixed)


class _Zone(BaseModel, extra="forbid", strict=True):
    role: ZoneRole
    material: PaletteRole
    points: list[tuple[int, int]]


class _Wall(BaseModel, extra="forbid", strict=True):
    elements: list[_Element]
    zones: list[_Zone]


class _Answer(BaseModel, extra="forbid", strict=True):
    sizes: list[tuple[int, int]]
    walls: list[_Wall]


def words(text: str) -> list[str]:
    try:
        data = _Answer.model_validate_json(text)
    except ValidationError as exc:
        raise TokenError(str(exc).splitlines()[0]) from exc
    result: list[str] = [Mark.ANSWER, Mark.TYPES, str(len(data.sizes))]
    result.extend(str(n) for size in data.sizes for n in size)
    for wall in data.walls:
        result.append(Mark.WALL)
        for element in wall.elements:
            result.extend(element.emit())
        for zone in wall.zones:
            result.extend([tok(zone.role), tok(zone.material), str(len(zone.points))])
            result.extend(str(n) for point in zone.points for n in point)
    return [*result, Mark.END]


def _element(r, cls):
    obj: dict = {"cls": cls, "x": r.number(), "y": r.number()}
    if cls is ElementClass.WINDOW:
        obj["size"] = int(r.take().split(":")[1])
    else:
        obj.update(w=r.number(), h=r.number())
    if r.peek() == Mark.FLOOR:
        r.take()
        obj["floor"] = r.number()
    if (kind := r.value(VariantKind)) is not None:
        obj["variant"] = [kind, r.number(), r.number()]
    if (role := r.value(PaletteRole)) is not None:
        obj["material"] = role
    if r.peek() == Mark.PARENT:
        r.take()
        obj["parent"] = r.number()
    for key, enum in (("trim", Trim), ("fixed", FixedField)):
        while (item := r.value(enum)) is not None:
            obj.setdefault(key, []).append(item)
    return obj


def _pairs(r):
    return [[r.number(), r.number()] for _ in range(r.number())]


def answer(encoded: list[str], cfg: Config) -> dict:
    r = tokens._Reader(encoded, cfg.tokens)
    r.expect(Mark.ANSWER)
    sizes = tokens._read_sizes(r, tokens.window_types(cfg))
    walls = []
    while r.peek() == Mark.WALL:
        r.take()
        elements, zones = [], []
        while (cls := r.value(ElementClass)) is not None:
            elements.append(_element(r, cls))
        while (role := r.value(ZoneRole)) is not None:
            zones.append({"role": role, "material": r.value(PaletteRole), "points": _pairs(r)})
        walls.append({"elements": elements, "zones": zones})
    r.expect(Mark.END)
    return {"sizes": sizes, "walls": walls}


def _sides(r):
    while r.peek() == Mark.SIDE:
        r.take()
        length = r.number()
        entrance = r.peek() == Mark.ENTRANCE
        if entrance:
            r.take()
        forbidden, openings = [], []
        while r.peek() == Mark.FORBIDDEN:
            r.take()
            forbidden.append([r.number(), r.number()])
        while (kind := r.value(tokens.OpeningKind)) is not None:
            openings.append({"kind": kind, "x": r.number(), "w": r.number()})
        side = {"length": length, "entrance": entrance, "forbidden": forbidden,
                "openings": openings}
        if r.peek() == Mark.GABLE:
            r.take()
            side["gable"] = _pairs(r)
        yield side


def condition(encoded: list[str], cfg: Config) -> dict:
    r = tokens._Reader(encoded, cfg.tokens)
    r.expect(Mark.HOUSE)
    mode, kind, n = r.take(), r.take(), r.number()
    house = {"mode": mode, "type": kind, "floors": n,
             "heights": [r.number() for _ in range(n)], "plinth": r.number(),
             "eaves": r.number(), "roof": r.take(), "style": r.take(),
             "trim": {trim: r.take() for trim in Trim}, "glazing": r.number(),
             "symmetry": r.number(), "grid": r.number(), "door": r.number()}
    materials = []
    while (role := r.value(PaletteRole)) is not None:
        materials.append([role, r.take()])
    sides = list(_sides(r))
    if r.at != len(encoded):
        raise TokenError("Новое условие не помещается в схему JSON")
    return {**house, "materials": materials, "sides": sides}


def _guide(cfg, json_layout):
    common = (
        f"Длины в целых шагах {cfg.tokens.grid_m} м, начало стены слева внизу, y вверх. "
        f"Типоразмеров окон до {tokens.window_types(cfg)}, индексы с нуля. "
        "Сначала размести заданные проёмы по порядку, сохрани x и ширину, затем остальные. "
        "Признак has:no запрещает соответствующий trim даже при наличии в примерах. "
        "Новые окна не пересекают запретные интервалы и проёмы. Покрой стены отделкой. "
        "У четырёх подсказок ноль означает отсутствие. glazing = 1 + процент остекления, "
        "symmetry = 1 без симметрии или 2 с ней, grid и door нумеруются с единицы "
        f"в порядке {', '.join(WindowGrid)} и {', '.join(DoorKind)} соответственно. "
        "Поля варианта идут в порядке вид, столбцы, строки. Родитель — индекс на этой стене.")
    if json_layout:
        return (common + " Верни только JSON с sizes (пары w,h) и walls в порядке sides. "
                "У каждой стены нужны elements и zones. Элемент имеет cls,x,y и либо size "
                "(индекс для окна), либо w,h. Допустимы floor,variant,material,parent,trim,fixed. "
                "Зона содержит role,material,points (пары x,y). Значения перечислений без "
                "префиксов из словаря.")
    return (common + f" После <house> режим, тип, этажность, высоты этажей, цоколь, карниз, "
            f"крыша, стиль, признаки {','.join(Trim)}, glazing symmetry grid door, пары mat kind. "
            "<side> длина [<entrance>] {<forbidden> x0 x1} {open:вид x w} [<gable> n {x y}]. "
            "<types> n {w h}. На стене сначала элементы, затем зоны. "
            "Элемент cls:вид x y (size:k для окна либо w h) [<floor> этаж] [var:вид cols rows] "
            "[mat:роль] [<parent> индекс] {trim:вид} {fix:поле}. Зона role:роль mat:роль n {x y}.")


def _dump(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def prompt(sheet: FacadeSheet, mode: Mode, cfg: Config, pool: llm.Pool, *, json_layout: bool):
    p = cfg.baselines.llm.prompt
    header = "Спроектируй фасады дома." if json_layout else llm.instruction(cfg)
    blocks = [header, p.mode[mode], _guide(cfg, json_layout),
              p.vocabulary.format(words=llm.words_of(cfg))]
    examples = pool.nearest(sheet, mode, cfg)
    for i, unit in enumerate([*examples, sheet]):
        words_in = tokens.condition(unit, mode, cfg)
        value = _dump(condition(words_in, cfg)) if json_layout else llm.record(words_in)
        label = f"{p.example.format(n=i + 1)}\n" if i < len(examples) else ""
        blocks.append(f"{label}{p.condition}\n{value}\n{p.answer}")
        if i < len(examples):
            encoded = tokens.answer(unit, mode, cfg)
            blocks.append(_dump(answer(encoded, cfg)) if json_layout else llm.record(encoded))
    return "\n\n".join(blocks)
