"""Стабы моделей шагов 1 и 4: интерфейс — как у моделей, ответ — заготовка из stub_data/.

Стаб 1: текст → HouseSpec — заготовка дома, из текста берутся этажность, стиль и отделка:
палитра и виды выводимых элементов (подоконник, наличник, ставни, козырёк, gf#212, gf#303).
Стаб 2: стена после развёртки + контекст → стена с элементами и зонами — готовые фасады
простого дома (tests/fixtures/simple_house.svg), один набор на оба режима; «задано условием»
(fixed) остаётся только у проёмов, которые есть на стороне плана. Заготовку один раз
сделало правило раскладки (gf#50), потом правило удалено (gf#60). Модель встанет на место
функций этого модуля, остальной конвейер не меняется.
"""

import json
from dataclasses import dataclass
from functools import cache
from importlib.resources import files

from genfacade.config import SpecStub
from genfacade.derive import canopy_for_roof
from genfacade.models import finish, words
from genfacade.schema import (
    EPS,
    ChimneySpot,
    Dormer,
    Element,
    ElementClass,
    FacadeSheet,
    HouseSpec,
    MaterialZone,
    Mode,
    PorchKind,
    PorchRoof,
    Refusal,
    Refused,
    Roof,
    RoofKind,
    Side,
    SideFacade,
)

DATA = files(__package__).joinpath("stub_data")
# Терраса по слову описания (gf#539): сторона входа (0), вынос и ширина заготовки, число столбов.
# Вид колонн, перил и настила не пишем — он берётся из стиля дома (styles.toml) на рендере,
# `PorchRoof` с пустыми полями читается старыми файлами разметки без изменений.
TERRACE_WORDS = ["террас", "веранд", "terrace", "veranda"]
TERRACE_DEPTH_M = 2.5
TERRACE_WIDTH_M = 3.0
TERRACE_POSTS = 3


class ModelError(Refused):
    """Модель (стаб) не может ответить на этот вход; code — почему, текст — подробность.
    attempts — попытки обученной модели из трассы (`pipeline.layout`), когда годного ответа
    за них нет (Refusal.MODEL_NO_ANSWER)."""

    def __init__(self, code: Refusal, detail: str, attempts: list[dict] | None = None):
        super().__init__(code, detail)
        self.attempts = attempts or []


@dataclass(frozen=True)
class LayoutContext:
    """Условие раскладки, общее для всех стен дома (`generation: Условие модели шага 4`)."""

    spec: HouseSpec
    mode: Mode
    text: str


def spec_model(text: str, cfg: SpecStub) -> HouseSpec:
    """Шаг 1: описание → параметры дома. Стаб: заготовка, этажей и стиль — по слову в тексте,
    палитра и виды выводимых элементов — отделка дома по тексту (models/finish.py); вид крыши —
    по слову, без слова — отделки, уклон и свес — по виду (gf#320); высота этажа и
    цоколь — заготовки, карниз — над последним этажом."""
    base = json.loads(DATA.joinpath("house.json").read_text())
    wing_phrases = [w for ws in cfg.wing_words.values() for w in ws]
    floors = words.first(words.without(text, wing_phrases, cfg.stem_tail),
                         cfg.floors_words, cfg.stem_tail) or base["floors"]
    wing_floors = words.first(text, cfg.wing_words, cfg.stem_tail)
    style = words.first(text, cfg.style_words, cfg.stem_tail) or base["style"]
    height = base["floor_heights_m"][0]
    house = finish.look(text, style, cfg)
    kind = words.first(text, cfg.roof_words, cfg.stem_tail) or house.roof
    roof = cfg.roof_shape.roof(kind, base["roof"]["material"])
    named_canopy = words.first(text, cfg.kind_words.get("canopy", {}), cfg.stem_tail)
    canopy = house.trim.canopy if named_canopy else canopy_for_roof(house.trim.canopy, roof.kind)
    trim = house.trim.model_copy(update={"canopy": canopy})
    chimneys, gutters = _roof_items(text, roof.kind is not RoofKind.FLAT, cfg)
    return HouseSpec.model_validate(base | {"roof": roof.model_dump(),
        "chimneys": chimneys, "gutters": gutters,
        "wing_floors": wing_floors, "gable_over_entrance": gable_over_entrance(text, cfg),
        "floors": floors, "floor_heights_m": [height] * floors,
        "style": style, "skylights": _skylights(text, roof, cfg),
        "dormers": _dormers(text, cfg, kind),
        "porch_roofs": _terrace(text, base, cfg, height, roof.kind),
        "eaves_m": round(base["plinth_m"] + height * floors, 3),
        "trim": trim.model_dump(), "materials": [m.model_dump() for m in house.materials]})


def _terrace(text: str, base: dict, cfg: SpecStub, height: float,
             roof_kind: RoofKind) -> list[PorchRoof]:
    """Терраса по описанию (gf#539, gf#562): «терраса» или «веранда» — крытая площадка на
    стороне входа (0), с настилом, перилами и столбами. «Без террасы» её убирает. Кровля
    одноэтажной террасы опирается на уровень 1-го этажа (не карниза 2-го); при плоской крыше
    дома (`RoofKind.FLAT`) — плоская плита толщиной 0,25 м, при скатной — односкатная (`SHED`)."""
    found = words.tokens(text)
    asked = any(words.phrase_at(found, i, TERRACE_WORDS, cfg.stem_tail)
                and not (i and found[i - 1] in cfg.negations) for i in range(len(found)))
    if not asked:
        return []
    plinth = base["plinth_m"]
    first_top = plinth + height
    bottom = max(first_top - 0.5, plinth + height * 0.5)
    if roof_kind is RoofKind.FLAT:
        kind, top = PorchKind.FLAT, bottom + 0.25
    else:
        kind, top = PorchKind.SHED, min(first_top, bottom + 0.35)
    return [PorchRoof(side=0, x_m=(0.0, TERRACE_WIDTH_M), depth_m=TERRACE_DEPTH_M,
                      bottom_m=round(bottom, 3), top_m=round(top, 3),
                      kind=kind, posts=TERRACE_POSTS, railing=True)]


def gable_over_entrance(text: str, cfg: SpecStub) -> bool:
    """Названо ли в тексте щипец над входом (gf#455)."""
    return words.first(text, {True: cfg.entrance_gable_words}, cfg.stem_tail) is True


def _roof_items(text: str, sloped: bool, cfg: SpecStub) -> tuple[list[ChimneySpot], bool]:
    """Труба и водосток дома (gf#454): труба — если названа и перед словом нет «без», в месте по
    настройке; водосток — по настройке, «без водостока» его убирает. У плоской крыши ни того, ни
    другого."""
    found = words.tokens(text)
    chimney, gutters = False, cfg.gutters_default
    for i, token in enumerate(found):
        before = found[i - 1] if i else ""
        no = before in cfg.negations
        if words.named(token, cfg.gutter_words, cfg.stem_tail):
            gutters = not no
        elif words.named(token, cfg.chimney_words, cfg.stem_tail) and not no and not (
                words.named(before, cfg.gutter_words, cfg.stem_tail)):
            chimney = True
    return ([ChimneySpot(along=cfg.chimney_at)] if chimney and sloped else []), (
        gutters and sloped)


def _skylights(text: str, roof: Roof, cfg: SpecStub) -> int:
    """Мансардные окна на скат: текст называет их, перед словом нет отрицания, крыша скатная."""
    found = words.tokens(text)
    named = [i for i in range(len(found))
             if words.phrase_at(found, i, cfg.skylights.words, cfg.stem_tail)
             and not (i and found[i - 1] in cfg.negations)]
    return cfg.skylights.default if named and roof.kind is not RoofKind.FLAT else 0


def _dormers(text: str, cfg: SpecStub, kind: RoofKind) -> list[Dormer]:
    """Слуховые окна по слову текста (gf#457): скатному дому — по дормеру на середине каждого
    карнизного ската; плана у шага 1 нет, скаты — по умолчанию из настроек (`dormers.on_eaves`
    ставит их по плану). «Без дормеров» — дормеров нет."""
    found, tail = words.tokens(text), cfg.stem_tail
    asked = any(words.phrase_at(found, i, cfg.dormer.words, tail)
                and not (i and found[i - 1] in cfg.negations) for i in range(len(found)))
    if not asked or kind is RoofKind.FLAT:
        return []
    return [Dormer(facing=f, at=0.5, width_m=cfg.dormer.width_m, roof=cfg.dormer.roof)
            for f in cfg.dormer.facings]


def layout_model(wall: SideFacade, ctx: LayoutContext) -> SideFacade:
    """Шаг 4: стена → элементы и зоны. Стаб: заготовка простого дома для этой стороны."""
    side = wall.side
    ready = _facades().get(side.index)
    if ready is None or abs(ready["length_m"] - side.length_m) > EPS:
        raise ModelError(Refusal.HOUSE_OUT_OF_MODEL,
                         f"стаб знает только простой дом 10 × 5 м (simple_house.svg): сторона "
                         f"{side.index} длиной {side.length_m:.2f} м ему не знакома")
    elements = [_planned(Element.model_validate(e), side) for e in ready["elements"]]
    zones = [MaterialZone.model_validate(z) for z in ready["zones"]]
    if ctx.spec.floors > 1:
        elements, zones = _upper_floors(elements, zones, ctx.spec)
    return wall.model_copy(update={"elements": elements, "zones": zones})


def _upper_floors(elements: list[Element], zones: list[MaterialZone],
                  spec: HouseSpec) -> tuple[list[Element], list[MaterialZone]]:
    """Повторяем оконный ряд заготовки, привязки плана остаются на первом этаже."""
    levels = spec.floor_levels()
    windows = {e.id for e in elements if e.cls is ElementClass.WINDOW}
    row = [e for e in elements if e.id in windows or e.parent in windows]
    result = [e.model_copy(update={"y_m": spec.eaves_m - e.h_m})
              if e.cls is ElementClass.CORNICE else e for e in elements]
    for floor, level in enumerate(levels[1:-1], start=2):
        for e in row:
            result.append(e.model_copy(update={
                "id": f"{e.id}_{floor}", "floor": floor, "fixed": [],
                "parent": f"{e.parent}_{floor}" if e.parent else None,
                "y_m": e.y_m + level - levels[0]}))
    top = max(y for zone in zones for _, y in zone.shape)
    return result, [z.model_copy(update={"shape": [
        (x, spec.eaves_m if y == top else y) for x, y in z.shape]}) for z in zones]


def _planned(e: Element, side: Side) -> Element:
    """fixed — только у проёма, который есть на стороне плана: в глухом режиме окна плана
    заделаны, задан один вход (`facade: Проёмы плана — условие`)."""
    on_plan = any(abs(o.x_m - e.x_m) <= EPS and abs(o.width_m - e.w_m) <= EPS
                  for o in side.openings)
    return e if on_plan else e.model_copy(update={"fixed": []})


def layout_all(sheet: FacadeSheet, ctx: LayoutContext) -> FacadeSheet:
    """Все стены дома при одном контексте (`facade: Общие параметры дома`)."""
    if len(sheet.facades) != len(_facades()):
        raise ModelError(Refusal.HOUSE_OUT_OF_MODEL,
                         f"стаб знает только простой дом из {len(_facades())} стен, "
                         f"а у плана их {len(sheet.facades)}")
    return sheet.model_copy(update={"facades": [layout_model(f, ctx) for f in sheet.facades]})


@cache
def _facades() -> dict[int, dict]:
    return {f["side"]: f for f in json.loads(DATA.joinpath("facades.json").read_text())}


def mesh_layout(sheet: FacadeSheet) -> FacadeSheet:
    """У меша нет проёмов плана. Масштабируем заготовку по ширине стены и высоте этажа."""
    template = json.loads(DATA.joinpath("house.json").read_text())
    scale = sheet.spec.floor_heights_m[0] / template["floor_heights_m"][0]
    walls = [_mesh_wall(w, sheet.spec, scale) for w in sheet.facades]
    return sheet.model_copy(update={"facades": walls})


def _mesh_wall(wall: SideFacade, spec: HouseSpec, scale: float) -> SideFacade:
    ready = _facades()[0 if wall.side.has_entrance else 1]
    width = wall.side.length_m / ready["length_m"]

    def height(y: float) -> float:
        return spec.plinth_m + (y - spec.plinth_m) * scale if y > spec.plinth_m else y

    elements = [Element.model_validate({**item, "fixed": [],
        "x_m": item["x_m"] * width, "w_m": item["w_m"] * width,
        "y_m": height(item["y_m"]), "h_m": item["h_m"] * scale})
        for item in ready["elements"]]
    zones = [MaterialZone.model_validate({**z, "shape": [(x * width, height(y))
                                                         for x, y in z["shape"]]})
             for z in ready["zones"]]
    elements, zones = _upper_floors(elements, zones, spec)
    return wall.model_copy(update={"elements": elements, "zones": zones})
