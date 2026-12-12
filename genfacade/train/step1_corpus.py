"""Генератор и валидатор корпуса диалогов шага 1 (gf#574).

Обратный синтез строит валидные структуры `Step1Response` (`create`, `edit`, `unsupported`,
`mixed`) и соответствующие живые запросы на русском (75 %) и английском (25 %) с покрытием всех
12 стилей, 6 крыш, 12 биомов, операций `wall_ops`, террас, декора, отрицаний, неявных описаний
стиля и 22 неподдерживаемых фич. Выгрузка в OpenAI/Qwen chat JSONL годится для обучения QLoRA
(`Qwen3-4B-Instruct-2507`) и для последующего обогащения рерайтерами.
"""

import json
import random
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from genfacade.config import Config, StyleRule
from genfacade.metrics import color_harmony
from genfacade.models.step1_schema import (
    DoorKind,
    MaterialPatch,
    PorchPatch,
    Step1Patch,
    Step1Response,
    WallOp,
    WallOpKind,
)
from genfacade.schema import (
    NONE_KIND,
    ColumnStyle,
    DeckMaterial,
    PaletteRole,
    PorchKind,
    RailingStyle,
    RoofKind,
    WallDecorKind,
    WindowGrid,
)

ModeKind = Literal["create", "edit", "unsupported", "mixed"]
LangKind = Literal["ru", "en"]

ALL_MODES: tuple[ModeKind, ...] = ("create", "edit", "unsupported", "mixed")
ALL_ROOFS: tuple[RoofKind, ...] = tuple(RoofKind)
ALL_WALL_OPS: tuple[WallOpKind, ...] = tuple(WallOpKind)
ALL_SIDES: tuple[str, ...] = ("N", "S", "E", "W", "all")

STATE_HEADER = "STATE:\n"
REQUEST_SPLIT = "\n\nREQUEST:\n"

SYSTEM_PROMPT = (
    "You are Step 1 of GenFacade. Convert a user request (RU or EN) and optional current house "
    "STATE JSON into a strict Step1Response JSON object:\n"
    '{"patch": {...}, "wall_ops": [...], "unsupported": [...], "reply": "..."}\n'
    "Allowed enums:\n"
    "- style: classic, modern, scandinavian, barnhouse, chalet, russian, russian_timber, "
    "american, craftsman, prairie, mediterranean, english\n"
    "- environment: classic_garden, modern_gravel, scandi_snow, barnhouse_meadow, alpine_snow, "
    "russian_birch, russian_forest, american_suburb, craftsman_hills, prairie_steppe, "
    "mediterranean_south, english_hedge\n"
    "- roof_kind: flat, gable, hip, shed, mansard, half_hip; roof_pitch_deg: 0..65\n"
    "- floors, wing_floors: 1..3; gable_over_entrance, shutters, casing, gutters: bool\n"
    "- window_grid: none, casement, colonial, craftsman, prairie, arch_fan, transom\n"
    "- door_kind: plain, panel6, double, sidelights, craftsman_glass, modern_strip, "
    "scandi_top_glass, arched_plank, colonial_transom\n"
    "- canopy: none, flat, gable, bracket, arched, posts\n"
    "- wall_decor: none, half_timber, quoins, pilasters\n"
    "- porch_roof: {enabled, roof_kind(flat|gable|hip|shed|main), "
    "columns(classic|timber|craftsman|steel), railings(balusters|cross|vertical|glass), "
    "deck(wood|stone|concrete)}\n"
    "- materials: {main|plinth|accent|trim|roof: {kind, color(#rrggbb)}}; accent_trim: #rrggbb\n"
    "- chimneys: 0..3; skylights: 0..6; dormers: 0..4\n"
    "- wall_ops: [{kind: regenerate_side|make_blind|make_panoramic, side: N|S|E|W|all}]\n"
    "Rules: output minimal delta in patch; keep palettes harmonious; never fake unsupported "
    "features (balcony, bay window, pool, fence, basement, elevator, etc.) — list them honestly "
    "in unsupported, explain in reply, and still apply any supported parts."
)

STYLE_PHRASES: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "classic": (
        ("в классическом стиле", "классический коттедж", "европейская классика"),
        ("in classic style", "classic cottage", "traditional European style"),
    ),
    "modern": (
        ("в стиле модерн", "современный минимализм", "в стиле хай-тек"),
        ("in modern style", "minimalist contemporary house", "hi-tech modern home"),
    ),
    "scandinavian": (
        ("в скандинавском стиле", "скандинавский дом", "в северном стиле"),
        ("in Scandinavian style", "Nordic timber home", "Scandinavian cottage"),
    ),
    "barnhouse": (
        ("в стиле барнхаус", "современный барнхаус", "амбарный дом"),
        ("in barnhouse style", "modern barnhouse", "contemporary barn home"),
    ),
    "chalet": (
        ("в стиле шале", "альпийское шале", "дом с фахверком и шале"),
        ("in chalet style", "Alpine chalet", "mountain chalet home"),
    ),
    "russian": (
        ("в русском стиле", "русский загородный дом", "русская дача"),
        ("in Russian style", "Russian country house", "traditional Russian dacha"),
    ),
    "russian_timber": (
        ("русский сруб", "из оцилиндрованного бревна", "деревянный дом из бруса"),
        ("Russian timber log house", "traditional log cabin", "hewn timber home"),
    ),
    "american": (
        ("в американском стиле", "колониальный дом", "американский фармхаус"),
        ("in American colonial style", "classic farmhouse", "American suburban home"),
    ),
    "craftsman": (
        ("в стиле крафтсмен", "бунгало крафтсмен", "американский крафтсмен"),
        ("in Craftsman style", "Craftsman bungalow", "arts-and-crafts cottage"),
    ),
    "prairie": (
        ("в стиле прерий", "дом в духе Фрэнка Ллойда Райта", "горизонтальный стиль прерий"),
        ("in Prairie style", "Prairie School residence", "Wright-inspired prairie home"),
    ),
    "mediterranean": (
        ("в средиземноморском стиле", "в стиле прованс", "тосканская вилла"),
        ("in Mediterranean style", "Tuscan villa", "Provençal coastal house"),
    ),
    "english": (
        ("в английском стиле", "георгианский особняк", "английский кирпичный дом"),
        ("in English Georgian style", "British brick manor", "classic English house"),
    ),
}

IMPLICIT_STYLE_PHRASES: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "mediterranean": (
        (
            "домик у моря с терракотовой черепицей и светлой штукатуркой",
            "южная вилла под черепичной крышей со ставнями",
        ),
        (
            "coastal villa with terracotta roof tiles and warm stucco",
            "sunny southern house with stucco walls and tiled roof",
        ),
    ),
    "chalet": (
        (
            "альпийский дом в горах с каменным низом и тёмным деревом",
            "горный дом с глубокими свесами и деревянными балками",
        ),
        (
            "Alpine mountain lodge with stone base and deep timber eaves",
            "ski-resort timber-and-stone house with wide overhangs",
        ),
    ),
    "russian_timber": (
        (
            "русская изба из медового бревна с резными наличниками",
            "уютный бревенчатый терем в сосновом бору",
        ),
        (
            "honey-colored log cabin with wide white window trims",
            "traditional pine log house nestled in the woods",
        ),
    ),
    "barnhouse": (
        (
            "строгий амбарный дом без свесов с тёмным металлом и деревом",
            "лаконичный дом-амбар с крутой двускаткой и графитовым фасадом",
        ),
        (
            "sleek zero-overhang dark metal barn with warm wood gables",
            "black corrugated-metal gable barn with pine accents",
        ),
    ),
    "modern": (
        (
            "белый минималистичный куб с чёрными рамами и панорамным стеклом",
            "строгая коробка из бетона и планкена без лишнего декора",
        ),
        (
            "white minimalist cube with black frames and floor-to-ceiling glass",
            "clean-lined concrete box with wood accents and no ornament",
        ),
    ),
    "scandinavian": (
        (
            "светлый северный дом с деревянной обшивкой и лаконичными окнами",
            "шведский коттедж цвета фалу-ред с белыми рамами",
        ),
        (
            "Nordic wood-clad cottage with crisp white trim in the snow",
            "Swedish Falu-red timber house with dark metal roof",
        ),
    ),
    "english": (
        (
            "строгий кирпичный особняк с симметричными окнами 6-на-6",
            "британский дом из красного кирпича с белыми каменными перемычками",
        ),
        (
            "symmetrical red-brick Georgian manor with stone lintels",
            "stately brick house with sash grids and manicured hedge",
        ),
    ),
    "american": (
        (
            "пригородный дом со светлым сайдингом и жалюзийными ставнями",
            "уютный фермерский дом с белой обшивкой и контрастной дверью",
        ),
        (
            "white clapboard suburban home with louvered shutters",
            "cozy white farmhouse with dark roof and brick foundation",
        ),
    ),
    "craftsman": (
        (
            "приземистое бунгало с сужающимися колоннами на каменных тумбах",
            "уютный дом в оливковых тонах с широкими деревянными наличниками",
        ),
        (
            "low-slung bungalow with tapered columns on stone piers",
            "earthy olive-toned cottage with wide timber casings",
        ),
    ),
    "prairie": (
        (
            "вытянутый по горизонтали дом с римским кирпичом и широкими выносами",
            "низкий дом с пологой вальмовой крышей и ленточными окнами",
        ),
        (
            "horizontally emphasized brick home with sweeping low eaves",
            "low-pitched hipped residence with banded ribbon windows",
        ),
    ),
    "classic": (
        (
            "парадный загородный особняк со штукатуркой слоновой кости и рустом",
            "солидный семейный дом с белыми колоннами и симметричным фасадом",
        ),
        (
            "stately ivory-stucco family residence with corner quoins",
            "timeless symmetrical house with classic white columns",
        ),
    ),
    "russian": (
        (
            "уютная подмосковная усадьба среди берёз с крыльцом под навесом",
            "загородный кирпично-деревянный дом с тёплой кровлей",
        ),
        (
            "cozy birch-grove country home with pitched roof and porch",
            "warm brick-and-wood country cottage with gabled canopy",
        ),
    ),
}

ROOF_PHRASES: dict[RoofKind, tuple[tuple[str, ...], tuple[str, ...]]] = {
    RoofKind.FLAT: (
        ("с плоской крышей", "плоская кровля"),
        ("with a flat roof", "flat parapet roof"),
    ),
    RoofKind.GABLE: (
        ("с двускатной крышей", "двускатная кровля"),
        ("with a gable roof", "pitched gable roof"),
    ),
    RoofKind.HIP: (
        ("с вальмовой крышей", "четырёхскатная вальмовая кровля"),
        ("with a hip roof", "four-slope hipped roof"),
    ),
    RoofKind.SHED: (
        ("с односкатной крышей", "односкатная кровля"),
        ("with a shed roof", "single-slope mono-pitch roof"),
    ),
    RoofKind.MANSARD: (
        ("с мансардной ломаной крышей", "мансардная кровля"),
        ("with a mansard roof", "broken-slope mansard roof"),
    ),
    RoofKind.HALF_HIP: (
        ("с полувальмовой крышей", "полувальмовая кровля"),
        ("with a half-hip roof", "jerkinhead half-hip roof"),
    ),
}

ENV_PHRASES: dict[str, tuple[str, str]] = {
    "classic_garden": ("в классическом саду", "in a classic manicured garden"),
    "modern_gravel": ("на участке с тёмным гравием и соснами", "on a modern gravel lot"),
    "scandi_snow": ("на заснеженной северной поляне", "in a snowy Nordic clearing"),
    "barnhouse_meadow": ("на открытом лугу с соснами", "in an open meadow"),
    "alpine_snow": ("в заснеженных Альпах", "in the snowy Alps"),
    "russian_birch": ("в берёзовой роще", "in a birch grove"),
    "russian_forest": ("в хвойном русском лесу", "in a pine forest"),
    "american_suburb": ("в зелёном американском пригороде", "in a green suburb"),
    "craftsman_hills": ("на зелёных холмах", "in wooded hills"),
    "prairie_steppe": ("в золотистой степи прерий", "on a golden prairie steppe"),
    "mediterranean_south": ("среди кипарисов на южном побережье", "among Mediterranean cypresses"),
    "english_hedge": ("в английском саду с живой изгородью", "in an English hedged garden"),
}

WALL_DECOR_PHRASES: dict[WallDecorKind, tuple[str, str]] = {
    WallDecorKind.HALF_TIMBER: ("с фахверковыми балками", "with half-timber beams"),
    WallDecorKind.QUOINS: ("с угловым рустом", "with corner quoins"),
    WallDecorKind.PILASTERS: ("с классическими пилястрами", "with facade pilasters"),
    WallDecorKind.NONE: ("без фасадного декора стен", "without wall decor"),
}

COLUMN_PHRASES: dict[ColumnStyle, tuple[str, str]] = {
    ColumnStyle.CLASSIC: ("белыми классическими колоннами", "classic white columns"),
    ColumnStyle.TIMBER: ("деревянными брусовыми столбами", "timber posts"),
    ColumnStyle.CRAFTSMAN: ("сужающимися колоннами крафтсмен", "tapered Craftsman columns"),
    ColumnStyle.STEEL: ("тонкими стальными стойками", "slim steel posts"),
}

RAILING_PHRASES: dict[RailingStyle, tuple[str, str]] = {
    RailingStyle.BALUSTERS: ("балясинами", "classic balusters"),
    RailingStyle.CROSS: ("крестовыми перилами", "cross-braced railings"),
    RailingStyle.VERTICAL: ("вертикальными рейками", "vertical slat railings"),
    RailingStyle.GLASS: ("стеклянным ограждением", "glass railings"),
}

DECK_PHRASES: dict[DeckMaterial, tuple[str, str]] = {
    DeckMaterial.WOOD: ("деревянным настилом", "wood decking"),
    DeckMaterial.STONE: ("каменным настилом", "stone terrace deck"),
    DeckMaterial.CONCRETE: ("бетонной площадкой", "concrete terrace deck"),
}

GRID_PHRASES: dict[WindowGrid, tuple[str, str]] = {
    WindowGrid.NONE: ("окна без раскладки", "clean frameless glass panes"),
    WindowGrid.CASEMENT: ("створчатые окна", "casement window mullions"),
    WindowGrid.COLONIAL: ("колониальная раскладка окон", "colonial window grids"),
    WindowGrid.CRAFTSMAN: ("переплёт крафтсмен в верхней трети", "Craftsman window grids"),
    WindowGrid.PRAIRIE: ("переплёт в стиле прерий", "Prairie-style window grids"),
    WindowGrid.ARCH_FAN: ("арочные окна с веерным переплётом", "arched fanlight windows"),
    WindowGrid.TRANSOM: ("окна с верхней фрамугой", "transom window grids"),
}

DOOR_PHRASES: dict[DoorKind, tuple[str, str]] = {
    DoorKind.PLAIN: ("гладкая входная дверь", "plain flush entry door"),
    DoorKind.PANEL6: ("филёнчатая дверь", "six-panel entry door"),
    DoorKind.DOUBLE: ("двупольная входная дверь", "double entry door"),
    DoorKind.SIDELIGHTS: ("дверь с боковыми стёклами", "door with sidelights"),
    DoorKind.CRAFTSMAN_GLASS: ("дверь крафтсмен со стеклом", "Craftsman glazed door"),
    DoorKind.MODERN_STRIP: ("современная дверь с узким стеклом", "modern vertical-glass door"),
    DoorKind.SCANDI_TOP_GLASS: ("скандинавская дверь с верхним окном", "Scandi top-glass door"),
    DoorKind.ARCHED_PLANK: ("арочная деревянная дверь", "arched plank door"),
    DoorKind.COLONIAL_TRANSOM: ("колониальная дверь с фрамугой", "colonial transom door"),
}

CANOPY_PHRASES: dict[str, tuple[str, str]] = {
    "none": ("без козырька над входом", "without an entrance canopy"),
    "flat": ("плоский козырёк над входом", "flat entry canopy"),
    "gable": ("двускатный козырёк над дверью", "gabled entry canopy"),
    "bracket": ("козырёк на кронштейнах", "bracketed door canopy"),
    "arched": ("арочный козырёк над дверью", "arched entry canopy"),
    "posts": ("навес на столбах у входа", "ported canopy on posts"),
}

SIDE_NAMES: dict[str, tuple[str, str]] = {
    "N": ("северную стену", "the north wall"),
    "S": ("южную стену", "the south wall"),
    "E": ("восточную стену", "the east wall"),
    "W": ("западную стену", "the west wall"),
    "all": ("все стены", "all walls"),
}

# 22 неподдерживаемые фичи: (канонический ярлык RU, фразы RU, фразы EN).
UNSUPPORTED_FEATURES: tuple[tuple[str, tuple[str, ...], tuple[str, ...]], ...] = (
    (
        "балкон",
        ("балкон на втором этаже", "выносной балкон", "открытый балкон"),
        ("a second-floor balcony", "a cantilevered balcony", "an open balcony"),
    ),
    (
        "лоджия",
        ("застеклённую лоджию", "уютную лоджию", "встроенную лоджию"),
        ("a recessed loggia", "a glazed loggia", "a corner loggia"),
    ),
    (
        "эркер",
        ("полукруглый эркер", "выступающий эркер", "эркер на два этажа"),
        ("a protruding bay window", "a rounded bay window", "a two-storey bay"),
    ),
    (
        "бассейн",
        ("открытый бассейн у дома", "бассейн на участке", "бассейн с подогревом"),
        ("a swimming pool", "an outdoor pool", "a backyard lap pool"),
    ),
    (
        "забор",
        ("высокий забор по периметру", "деревянный забор", "глухой забор вокруг участка"),
        ("a perimeter fence", "a wooden privacy fence", "a tall boundary fence"),
    ),
    (
        "подземный гараж",
        ("подземный гараж с пандусом", "въезд в подземный гараж", "подземный паркинг"),
        ("an underground garage", "a subterranean garage", "a basement parking ramp"),
    ),
    (
        "вертолётная площадка",
        ("вертолётную площадку на крыше", "площадку для вертолёта", "вертолётную зону"),
        ("a rooftop helipad", "a private helipad", "a helicopter landing pad"),
    ),
    (
        "лифт",
        ("панорамный лифт на фасаде", "наружный лифт", "шахту лифта снаружи"),
        ("an exterior elevator", "a glass lift shaft", "an outdoor passenger lift"),
    ),
    (
        "ротонда",
        ("ротонду с куполом", "угловую ротонду", "колоннадную ротонду"),
        ("a domed rotunda", "a corner rotunda", "a pillared rotunda"),
    ),
    (
        "зимний сад",
        ("пристроенный зимний сад", "стеклянный зимний сад", "отапливаемый зимний сад"),
        ("a glass winter garden", "an attached conservatory", "a sunlit winter garden"),
    ),
    (
        "башня",
        ("угловую смотровую башню", "башенку со шпилем", "каменную башню"),
        ("a corner turret tower", "a lookout tower", "a stone spire turret"),
    ),
    (
        "сауна",
        ("отдельную баню-сауну рядом", "пристроенную сауну", "финскую сауну на участке"),
        ("an outdoor sauna", "an attached sauna", "a backyard Finnish sauna"),
    ),
    (
        "беседка",
        ("садовую беседку во дворе", "беседку с мангалом", "летнюю беседку"),
        ("a garden gazebo", "a backyard pavilion", "a timber summerhouse"),
    ),
    (
        "теплица",
        ("теплицу вдоль южной стены", "стеклянную теплицу", "пристроенную теплицу"),
        ("an attached greenhouse", "a glasshouse", "a garden greenhouse"),
    ),
    (
        "солнечные панели",
        ("солнечные панели на скатах", "солнечные батареи на крыше", "фотопанели"),
        ("rooftop solar panels", "photovoltaic panels", "a solar array on the roof"),
    ),
    (
        "кованая ограда",
        ("кованую ограду перед домом", "чугунную ограду", "ажурную кованую ограду"),
        ("a wrought-iron fence", "an ornate iron gate", "a cast-iron perimeter railing"),
    ),
    (
        "фонтан",
        ("фонтан перед входом", "каменный фонтан во дворе", "каскадный фонтан"),
        ("a courtyard fountain", "a front-yard fountain", "a tiered stone fountain"),
    ),
    (
        "пруд",
        ("декоративный пруд у террасы", "пруд с мостиком", "садовый водоём-пруд"),
        ("a decorative pond", "a garden koi pond", "a backyard pond with bridge"),
    ),
    (
        "мансардный балкон",
        ("мансардный балкон-террасу в крыше", "балкон в скате кровли", "вырез-балкон в крыше"),
        ("a roof-cutout balcony", "a mansard balcony", "a recessed roof terrace"),
    ),
    (
        "цокольный этаж",
        ("полноценный цокольный этаж с окнами", "подземный цокольный этаж", "жилой цоколь"),
        ("a walk-out basement floor", "a full basement level", "a daylight cellar storey"),
    ),
    (
        "зона барбекю",
        ("уличную зону барбекю с печью", "открытую кухню-барбекю", "мангальную зону"),
        ("an outdoor BBQ kitchen", "a patio grill station", "a backyard barbecue area"),
    ),
    (
        "наружная лестница",
        ("винтовую наружную лестницу", "пожарную лестницу снаружи", "уличную лестницу вверх"),
        ("an exterior spiral staircase", "an outdoor staircase", "an external fire escape"),
    ),
)

CREATE_OPENERS_RU: tuple[str, ...] = (
    "Спроектируй",
    "Сделай",
    "Нужен",
    "Хочу",
    "Нарисуй",
    "Подбери фасады:",
    "Построй концепт:",
)
CREATE_OPENERS_EN: tuple[str, ...] = (
    "Design",
    "Create",
    "I want",
    "Build a facade concept for",
    "Generate",
    "Please make",
)
FLOOR_RU: dict[int, tuple[str, ...]] = {
    1: ("одноэтажный дом", "дом в 1 этаж", "компактный одноэтажный коттедж"),
    2: ("двухэтажный дом", "дом в 2 этажа", "семейный двухэтажный коттедж"),
    3: ("трёхэтажный дом", "дом в 3 этажа", "просторный трёхэтажный особняк"),
}
FLOOR_EN: dict[int, tuple[str, ...]] = {
    1: ("a one-storey house", "a single-floor cottage", "a 1-floor home"),
    2: ("a two-storey house", "a 2-floor family home", "a two-story residence"),
    3: ("a three-storey house", "a 3-floor villa", "a tall three-story manor"),
}


@dataclass(frozen=True)
class CorpusRecord:
    """Одна размеченная запись корпуса шага 1."""

    id: str
    mode: ModeKind
    lang: LangKind
    state: dict[str, object] | None
    prompt: str
    response: Step1Response

    def to_chat_example(self) -> dict[str, object]:
        """Форматировать запись в стандартный OpenAI/Qwen chat JSONL."""
        if self.state is None:
            user_content = self.prompt
        else:
            state_json = json.dumps(self.state, ensure_ascii=False, separators=(",", ":"))
            user_content = f"{STATE_HEADER}{state_json}{REQUEST_SPLIT}{self.prompt}"
        assistant_json = json.dumps(
            self.response.model_dump(mode="json", exclude_none=True),
            ensure_ascii=False,
            separators=(",", ":"),
        )
        return {
            "id": self.id,
            "mode": self.mode,
            "lang": self.lang,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
                {"role": "assistant", "content": assistant_json},
            ],
        }


@dataclass(frozen=True)
class CorpusStats:
    """Сводка валидированного корпуса (`train` + `test`)."""

    train_count: int
    test_count: int
    modes: dict[str, int]
    langs: dict[str, int]
    styles: dict[str, int]
    roofs: dict[str, int]
    wall_ops: dict[str, int]
    environments: dict[str, int]
    unsupported_records: int


def normalize_prompt(prompt: str) -> str:
    """Нормализация текста промпта для проверки дублей и утечки train/test."""
    return " ".join(prompt.lower().strip().split())


def write_jsonl(records: Sequence[CorpusRecord], path: Path) -> None:
    """Сохранить записи корпуса в UTF-8 JSONL (формат chat messages)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        json.dumps(rec.to_chat_example(), ensure_ascii=False)
        for rec in records
    ]
    path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")


def read_jsonl(path: Path) -> list[CorpusRecord]:
    """Прочитать корпус из JSONL с восстановлением `state`, `prompt` и `Step1Response`."""
    records: list[CorpusRecord] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        obj = json.loads(line)
        messages = obj["messages"]
        user_content: str = messages[1]["content"]
        state, prompt = _split_user_content(user_content)
        response = Step1Response.model_validate_json(messages[2]["content"])
        records.append(
            CorpusRecord(
                id=obj["id"],
                mode=obj["mode"],
                lang=obj["lang"],
                state=state,
                prompt=prompt,
                response=response,
            )
        )
    return records


def _split_user_content(content: str) -> tuple[dict[str, object] | None, str]:
    if content.startswith(STATE_HEADER) and REQUEST_SPLIT in content:
        raw_state, prompt = content[len(STATE_HEADER):].split(REQUEST_SPLIT, 1)
        parsed = json.loads(raw_state)
        return parsed, prompt
    return None, content


@dataclass(frozen=True)
class _GenContext:
    """Общие справочники и ГПСЧ для генерации записей одного сплита."""

    styles: list[str]
    envs: list[str]
    cfg: Config
    rng: random.Random


@dataclass
class _EditDraft:
    """Черновик правки: исходное состояние, собираемый патч, wall_ops и фразы."""

    state: dict[str, object]
    patch_data: dict[str, object]
    wall_ops: list[WallOp]
    clauses: list[str]
    lang: LangKind
    slot_num: int

    @property
    def lang_idx(self) -> int:
        return 0 if self.lang == "ru" else 1


def build_records(
    count: int,
    *,
    seed: int,
    prefix: str,
    cfg: Config,
    exclude_prompts: set[tuple[str, str]] | None = None,
) -> list[CorpusRecord]:
    """Собрать `count` валидных, разнообразных записей корпуса с гарантированным покрытием."""
    if count <= 0:
        raise ValueError(f"count должен быть > 0, получено {count}")
    rng = random.Random(seed)  # noqa: S311
    ctx = _GenContext(
        styles=sorted(cfg.styles.styles),
        envs=sorted(cfg.viewer.house3d.environments),
        cfg=cfg,
        rng=rng,
    )
    mode_slots = _schedule_modes(count)
    lang_slots = _schedule_langs(count, rng)

    records: list[CorpusRecord] = []
    seen: set[tuple[str, str]] = set(exclude_prompts) if exclude_prompts else set()
    counters: Counter[str] = Counter()

    for idx, (mode, lang) in enumerate(zip(mode_slots, lang_slots, strict=True)):
        slot_num = counters[mode]
        counters[mode] += 1
        rec_id = f"{prefix}-{idx + 1:05d}"
        records.append(_generate_unique_record(rec_id, mode, lang, slot_num, ctx, seen))
    return records


def _schedule_modes(count: int) -> list[ModeKind]:
    """Распределение: 45 % create, 35 % edit, 20 % unsupported+mixed (поровну)."""
    n_create = round(count * 0.45)
    n_edit = round(count * 0.35)
    n_rem = max(0, count - n_create - n_edit)
    n_unsupported = n_rem // 2
    n_mixed = n_rem - n_unsupported
    slots: list[ModeKind] = (
        ["create"] * n_create
        + ["edit"] * n_edit
        + ["unsupported"] * n_unsupported
        + ["mixed"] * n_mixed
    )
    return slots[:count]


def _schedule_langs(count: int, rng: random.Random) -> list[LangKind]:
    """Распределение языков: 75 % ru, 25 % en."""
    n_en = round(count * 0.25)
    langs: list[LangKind] = ["ru"] * (count - n_en) + ["en"] * n_en
    rng.shuffle(langs)
    return langs


def _generate_unique_record(
    rec_id: str,
    mode: ModeKind,
    lang: LangKind,
    slot_num: int,
    ctx: _GenContext,
    seen: set[tuple[str, str]],
) -> CorpusRecord:
    builders = {
        "create": _gen_create,
        "edit": _gen_edit,
        "unsupported": _gen_unsupported,
        "mixed": _gen_mixed,
    }
    builder = builders[mode]
    for attempt in range(40):
        rec = builder(rec_id, lang, slot_num, ctx, attempt)
        key = (rec.mode, normalize_prompt(rec.prompt))
        if key not in seen:
            seen.add(key)
            return rec
    raise RuntimeError(f"Не удалось сгенерировать уникальный промпт для {rec_id} ({mode}/{lang})")


def _pick_template(templates: Sequence[str], salt: int, rng: random.Random) -> str:
    return templates[salt % len(templates)] if salt else rng.choice(templates)


def _pick_different[T](items: Sequence[T], current: T, slot_num: int, rng: random.Random) -> T:
    target = items[slot_num % len(items)]
    if target == current:
        return rng.choice([x for x in items if x != current])
    return target


def _pick_harmonious_palette(
    style: str,
    cfg: Config,
    rng: random.Random,
) -> tuple[dict[PaletteRole, MaterialPatch], str | None]:
    """Подобрать гармоничную палитру OKLCH (score >= MIN_SCORE) для стиля."""
    rule: StyleRule = cfg.styles.styles[style]
    theme = rng.choice(rule.theme)
    colors, score = color_harmony.varied_palette(rng, theme.colors, style)
    if score < color_harmony.MIN_SCORE:
        colors = dict(theme.colors)
    materials = {
        role: MaterialPatch(kind=_weighted_pick(weights, rng), color=colors[role])
        for role, weights in rule.palette.items()
    }
    return materials, theme.accent_trim


def _weighted_pick(weights: dict[str, float], rng: random.Random) -> str:
    keys = list(weights)
    return rng.choices(keys, [weights[k] for k in keys])[0]


def _make_state(style: str, ctx: _GenContext) -> dict[str, object]:
    """Синтетический компактный `Step1State` в формате `extract_step1_state`."""
    rng = ctx.rng
    rule = ctx.cfg.styles.styles[style]
    roof_kind = rng.choice(ALL_ROOFS)
    pitch = 0.0 if roof_kind is RoofKind.FLAT else rule.pitch_deg.get(roof_kind, 28.0)
    materials, accent_trim = _pick_harmonious_palette(style, ctx.cfg, rng)
    lengths = (round(rng.uniform(7.5, 13.0), 1), round(rng.uniform(6.0, 10.5), 1))
    side_specs = (
        (0, "Юг", "S", lengths[0], True),
        (1, "Восток", "E", lengths[1], False),
        (2, "Север", "N", lengths[0], False),
        (3, "Запад", "W", lengths[1], False),
    )
    sides = [
        {
            "index": idx,
            "world_side": ws,
            "code": code,
            "length_m": ln,
            "has_entrance": ent,
            "windows": rng.randint(1, 4),
            "doors": 1 if ent else 0,
        }
        for idx, ws, code, ln, ent in side_specs
    ]
    return {
        "style": style,
        "floors": rng.choice((1, 2, 2, 3)),
        "wing_floors": None,
        "roof_kind": roof_kind.value,
        "roof_pitch_deg": pitch,
        "gable_over_entrance": rng.choice((True, False)),
        "materials": {
            role.value: {"kind": mp.kind, "color": mp.color}
            for role, mp in materials.items()
        },
        "accent_trim": accent_trim,
        "door_kind": _weighted_pick(rule.trim.door, rng),
        "shutters": rng.choice((True, False)),
        "casing": rng.choice((True, False)),
        "canopy": _weighted_pick(rule.trim.canopy, rng),
        "porch_roof": rng.choice((True, False)),
        "gutters": rng.choice((True, False)),
        "chimneys": rng.randint(0, 2),
        "skylights": rng.choice((0, 0, 2)),
        "dormers": rng.choice((0, 0, 1)),
        "sides": sides,
    }


def _gen_create(
    rec_id: str, lang: LangKind, slot_num: int, ctx: _GenContext, salt: int
) -> CorpusRecord:
    rng = ctx.rng
    style = ctx.styles[slot_num % len(ctx.styles)]
    roof_kind = ALL_ROOFS[slot_num % len(ALL_ROOFS)]
    env = (
        ctx.envs[slot_num % len(ctx.envs)]
        if slot_num < len(ctx.envs) or rng.random() < 0.65
        else None
    )
    floors = (slot_num % 3) + 1 if slot_num < 9 else rng.choice((1, 2, 2, 3))
    patch_data: dict[str, object] = {"style": style, "floors": floors, "roof_kind": roof_kind}
    if env is not None:
        patch_data["environment"] = env
    if slot_num % 3 != 2:
        materials, accent_trim = _pick_harmonious_palette(style, ctx.cfg, rng)
        patch_data["materials"] = materials
        if accent_trim is not None:
            patch_data["accent_trim"] = accent_trim

    clauses = _create_base_clauses(style, roof_kind, floors, env, slot_num % 4 == 1, lang, rng)
    _add_create_extras(patch_data, clauses, slot_num, lang, ctx)
    prompt = _compose_create_prompt(clauses, lang, rng, salt)
    reply = _create_reply(style, roof_kind, floors, lang, rng)
    response = Step1Response.model_validate(
        {"patch": Step1Patch.model_validate(patch_data), "reply": reply}
    )
    return CorpusRecord(rec_id, "create", lang, None, prompt, response)


def _create_base_clauses(
    style: str,
    roof_kind: RoofKind,
    floors: int,
    env: str | None,
    implicit: bool,
    lang: LangKind,
    rng: random.Random,
) -> list[str]:
    lang_idx = 0 if lang == "ru" else 1
    floor_text = rng.choice(FLOOR_RU[floors] if lang == "ru" else FLOOR_EN[floors])
    if implicit:
        clauses = [rng.choice(IMPLICIT_STYLE_PHRASES[style][lang_idx]), floor_text]
    else:
        clauses = [f"{floor_text} {rng.choice(STYLE_PHRASES[style][lang_idx])}"]
    clauses.append(rng.choice(ROOF_PHRASES[roof_kind][lang_idx]))
    if env is not None:
        clauses.append(ENV_PHRASES[env][lang_idx])
    return clauses


def _add_create_extras(
    patch_data: dict[str, object],
    clauses: list[str],
    slot_num: int,
    lang: LangKind,
    ctx: _GenContext,
) -> None:
    rng = ctx.rng
    lang_idx = 0 if lang == "ru" else 1
    if slot_num % 5 == 0 or rng.random() < 0.35:
        _attach_porch(clauses, patch_data, lang_idx, rng)
    if slot_num % 6 == 2 or rng.random() < 0.25:
        decor = rng.choice(
            (WallDecorKind.HALF_TIMBER, WallDecorKind.QUOINS, WallDecorKind.PILASTERS)
        )
        patch_data["wall_decor"] = decor
        clauses.append(WALL_DECOR_PHRASES[decor][lang_idx])
    if slot_num % 4 == 3 or rng.random() < 0.3:
        _attach_negation(rng, patch_data, clauses, lang_idx)
    _attach_openings_extras(patch_data, clauses, lang_idx, ctx)
    _attach_roof_counts(patch_data, clauses, lang_idx, rng)


def _attach_openings_extras(
    patch_data: dict[str, object],
    clauses: list[str],
    lang_idx: int,
    ctx: _GenContext,
) -> None:
    specs: tuple[tuple[float, str, Sequence[object], dict[object, tuple[str, str]]], ...] = (
        (0.30, "window_grid", tuple(WindowGrid), dict(GRID_PHRASES)),
        (0.25, "door_kind", tuple(DoorKind), dict(DOOR_PHRASES)),
        (0.20, "canopy", tuple(ctx.cfg.derive.canopy), dict(CANOPY_PHRASES)),
    )
    for prob, field, pool, phrases in specs:
        if ctx.rng.random() < prob:
            chosen = ctx.rng.choice(pool)
            patch_data[field] = chosen
            clauses.append(phrases[chosen][lang_idx])


def _attach_porch(
    clauses: list[str], patch_data: dict[str, object], lang_idx: int, rng: random.Random
) -> None:
    cols = rng.choice(tuple(ColumnStyle))
    rails = rng.choice(tuple(RailingStyle))
    deck = rng.choice(tuple(DeckMaterial))
    roof = rng.choice(tuple(PorchKind))
    patch_data["porch_roof"] = PorchPatch(
        enabled=True, roof_kind=roof, columns=cols, railings=rails, deck=deck
    )
    lead = "с крытой террасой" if lang_idx == 0 else "with a covered porch"
    clauses.append(
        f"{lead} ({COLUMN_PHRASES[cols][lang_idx]}, "
        f"{RAILING_PHRASES[rails][lang_idx]}, {DECK_PHRASES[deck][lang_idx]})"
    )


def _attach_negation(
    rng: random.Random, patch_data: dict[str, object], clauses: list[str], lang_idx: int
) -> None:
    options: tuple[tuple[str, object, str, str], ...] = (
        ("shutters", False, "без ставен", "without shutters"),
        ("casing", False, "без наличников", "no window casings"),
        ("gutters", False, "без водостока", "without gutters"),
        ("porch_roof", PorchPatch(enabled=False), "без террасы", "no porch"),
    )
    field, val, ru_txt, en_txt = rng.choice(options)
    if field not in patch_data:
        patch_data[field] = val
        clauses.append(ru_txt if lang_idx == 0 else en_txt)


def _attach_roof_counts(
    patch_data: dict[str, object], clauses: list[str], lang_idx: int, rng: random.Random
) -> None:
    specs: tuple[tuple[float, str, tuple[int, ...], tuple[str, str], tuple[str, str]], ...] = (
        (0.25, "chimneys", (1, 2), ("с 1 дымоходом", "с 2 дымоходами"),
         ("with 1 chimney", "with 2 chimneys")),
        (0.20, "skylights", (2, 4), ("с 2 мансардными окнами", "с 4 мансардными окнами"),
         ("with 2 skylights", "with 4 skylights")),
        (0.15, "dormers", (1, 2), ("с 1 слуховым окном", "с 2 дормерами"),
         ("with 1 dormer", "with 2 dormers")),
    )
    for prob, field, values, ru_labels, en_labels in specs:
        if rng.random() < prob:
            pick_idx = rng.randrange(len(values))
            patch_data[field] = values[pick_idx]
            clauses.append((ru_labels if lang_idx == 0 else en_labels)[pick_idx])


def _compose_create_prompt(
    clauses: list[str], lang: LangKind, rng: random.Random, salt: int
) -> str:
    head, tail = clauses[0], clauses[1:]
    rng.shuffle(tail)
    opener = rng.choice(CREATE_OPENERS_RU if lang == "ru" else CREATE_OPENERS_EN)
    joiner = rng.choice((", ", " — ", "; ")) if tail else ""
    body = head + (joiner + ", ".join(tail) if tail else "")
    suffixes = (
        ("", ", пожалуйста", " для семьи", " для загородного участка", " в спокойной палитре")
        if lang == "ru"
        else ("", ", please", " for a family plot", " with balanced proportions", " in calm tones")
    )
    suffix = _pick_template(suffixes, salt, rng)
    return f"{opener} {body}{suffix}."


def _create_reply(
    style: str, roof_kind: RoofKind, floors: int, lang: LangKind, rng: random.Random
) -> str:
    if lang == "ru":
        templates = (
            f"Собрал параметры: стиль {style}, {floors} эт., крыша {roof_kind.value}.",
            f"Готово: {floors}-этажный дом ({style}), кровля {roof_kind.value}.",
            f"Принял описание: стиль {style}, этажей {floors}, крыша {roof_kind.value}.",
        )
    else:
        templates = (
            f"Configured {floors}-storey {style} house with {roof_kind.value} roof.",
            f"Ready: {style} style, {floors} floor(s), {roof_kind.value} roof.",
            f"Applied concept: {style}, {floors} storey(s), {roof_kind.value} roof.",
        )
    return rng.choice(templates)


def _new_edit_draft(lang: LangKind, slot_num: int, ctx: _GenContext) -> _EditDraft:
    state = _make_state(ctx.rng.choice(ctx.styles), ctx)
    return _EditDraft(state=state, patch_data={}, wall_ops=[], clauses=[],
                      lang=lang, slot_num=slot_num)


def _build_edit_response(
    draft: _EditDraft, reply: str, unsupported: list[str] | None = None
) -> Step1Response:
    payload: dict[str, object] = {
        "patch": Step1Patch.model_validate(draft.patch_data),
        "wall_ops": draft.wall_ops,
        "reply": reply,
    }
    if unsupported:
        payload["unsupported"] = unsupported
    return Step1Response.model_validate(payload)


def _gen_edit(
    rec_id: str, lang: LangKind, slot_num: int, ctx: _GenContext, salt: int
) -> CorpusRecord:
    draft = _new_edit_draft(lang, slot_num, ctx)
    _apply_edit_ops(draft, ctx)
    prompt = _compose_edit_prompt(draft.clauses, lang, ctx.rng, salt)
    reply = _edit_reply(draft.clauses, lang, ctx.rng)
    response = _build_edit_response(draft, reply)
    return CorpusRecord(rec_id, "edit", lang, draft.state, prompt, response)


def _apply_edit_ops(draft: _EditDraft, ctx: _GenContext) -> None:
    op_pool = (
        "wall_op", "style", "roof", "color", "toggle",
        "porch", "decor", "env", "grid_door", "counts",
    )
    slot = draft.slot_num
    if slot < len(ALL_WALL_OPS):
        chosen = ["wall_op"]
    elif slot < len(ALL_WALL_OPS) + len(ctx.styles):
        chosen = ["style"]
    elif slot < len(ALL_WALL_OPS) + len(ctx.styles) + len(ALL_ROOFS):
        chosen = ["roof"]
    else:
        chosen = ctx.rng.sample(op_pool, k=ctx.rng.choice((1, 1, 2, 2, 3)))

    for op in chosen:
        _run_single_edit_op(op, draft, ctx)


def _run_single_edit_op(op: str, draft: _EditDraft, ctx: _GenContext) -> None:
    handlers = {
        "wall_op": _op_wall,
        "style": _op_style,
        "roof": _op_roof,
        "color": _op_color,
        "toggle": _op_toggle,
        "porch": _op_porch,
        "decor": _op_decor,
        "env": _op_env,
        "grid_door": _op_grid_or_door,
        "counts": _op_counts,
    }
    handlers[op](draft, ctx)


def _op_decor(draft: _EditDraft, ctx: _GenContext) -> None:
    decor = ctx.rng.choice(tuple(WallDecorKind))
    draft.patch_data["wall_decor"] = decor
    draft.clauses.append(WALL_DECOR_PHRASES[decor][draft.lang_idx])


def _op_env(draft: _EditDraft, ctx: _GenContext) -> None:
    env = ctx.rng.choice(ctx.envs)
    draft.patch_data["environment"] = env
    prefix = "поменяй окружение:" if draft.lang_idx == 0 else "switch environment to"
    draft.clauses.append(f"{prefix} {ENV_PHRASES[env][draft.lang_idx]}")


def _op_counts(draft: _EditDraft, ctx: _GenContext) -> None:
    before = len(draft.clauses)
    _attach_roof_counts(draft.patch_data, draft.clauses, draft.lang_idx, ctx.rng)
    if len(draft.clauses) == before:
        draft.patch_data["chimneys"] = 1
        draft.clauses.append("добавь дымоход" if draft.lang_idx == 0 else "add a chimney")


def _op_wall(draft: _EditDraft, ctx: _GenContext) -> None:
    kind = ALL_WALL_OPS[draft.slot_num % len(ALL_WALL_OPS)]
    side = ctx.rng.choice(ALL_SIDES)
    draft.wall_ops.append(WallOp(kind=kind, side=side))
    side_txt = SIDE_NAMES[side][draft.lang_idx]
    templates: dict[WallOpKind, tuple[str, str]] = {
        WallOpKind.MAKE_BLIND: (
            f"сделай {side_txt} глухой без окон",
            f"make {side_txt} blind",
        ),
        WallOpKind.MAKE_PANORAMIC: (
            f"поставь панорамные окна на {side_txt}",
            f"make windows panoramic on {side_txt}",
        ),
        WallOpKind.REGENERATE_SIDE: (
            f"перегенерируй раскладку проёмов ({side_txt})",
            f"regenerate openings on {side_txt}",
        ),
    }
    draft.clauses.append(templates[kind][draft.lang_idx])


def _record_choice[T](
    draft: _EditDraft,
    field: str,
    target: T,
    phrases: dict[T, tuple[tuple[str, ...], tuple[str, ...]]],
    leads: tuple[str, str],
    rng: random.Random,
) -> None:
    draft.patch_data[field] = target
    phrase = rng.choice(phrases[target][draft.lang_idx])
    draft.clauses.append(f"{leads[draft.lang_idx]} {phrase}")


def _op_style(draft: _EditDraft, ctx: _GenContext) -> None:
    target = _pick_different(ctx.styles, str(draft.state["style"]), draft.slot_num, ctx.rng)
    _record_choice(
        draft, "style", target, STYLE_PHRASES, ("переодень дом", "restyle the house"), ctx.rng
    )


def _op_roof(draft: _EditDraft, ctx: _GenContext) -> None:
    cur = RoofKind(str(draft.state["roof_kind"]))
    target = _pick_different(ALL_ROOFS, cur, draft.slot_num, ctx.rng)
    _record_choice(
        draft, "roof_kind", target, ROOF_PHRASES, ("поменяй крышу:", "change the roof:"), ctx.rng
    )


def _op_color(draft: _EditDraft, ctx: _GenContext) -> None:
    style = str(draft.patch_data.get("style", draft.state["style"]))
    materials, accent_trim = _pick_harmonious_palette(style, ctx.cfg, ctx.rng)
    draft.patch_data["materials"] = materials
    if accent_trim is not None:
        draft.patch_data["accent_trim"] = accent_trim
    main_hex = materials[PaletteRole.MAIN].color
    roof_hex = materials[PaletteRole.ROOF].color
    if draft.lang_idx == 0:
        draft.clauses.append(f"обнови палитру: стены {main_hex}, кровля {roof_hex}")
    else:
        draft.clauses.append(f"update palette: walls {main_hex}, roof {roof_hex}")


def _op_toggle(draft: _EditDraft, ctx: _GenContext) -> None:
    specs: tuple[tuple[str, tuple[str, str], tuple[str, str]], ...] = (
        ("shutters", ("добавь ставни", "add shutters"), ("убери ставни", "remove shutters")),
        ("casing", ("добавь наличники", "add casings"), ("убери наличники", "remove casings")),
        ("gutters", ("включи водосток", "add gutters"), ("убери водосток", "remove gutters")),
    )
    field, on_txt, off_txt = ctx.rng.choice(specs)
    new_val = not bool(draft.state[field])
    draft.patch_data[field] = new_val
    draft.clauses.append((on_txt if new_val else off_txt)[draft.lang_idx])


def _op_porch(draft: _EditDraft, ctx: _GenContext) -> None:
    if bool(draft.state["porch_roof"]) and ctx.rng.random() < 0.5:
        draft.patch_data["porch_roof"] = PorchPatch(enabled=False)
        draft.clauses.append("убери террасу" if draft.lang_idx == 0 else "remove the porch")
        return
    _attach_porch(draft.clauses, draft.patch_data, draft.lang_idx, ctx.rng)


def _op_grid_or_door(draft: _EditDraft, ctx: _GenContext) -> None:
    if ctx.rng.random() < 0.5:
        field, pool, phrases = "window_grid", tuple(WindowGrid), dict(GRID_PHRASES)
        leads = ("поменяй раскладку окон:", "switch windows to")
    else:
        field, pool, phrases = "door_kind", tuple(DoorKind), dict(DOOR_PHRASES)
        leads = ("замени дверь на:", "replace door with")
    chosen = ctx.rng.choice(pool)
    draft.patch_data[field] = chosen
    draft.clauses.append(f"{leads[draft.lang_idx]} {phrases[chosen][draft.lang_idx]}")


def _compose_edit_prompt(
    clauses: list[str], lang: LangKind, rng: random.Random, salt: int
) -> str:
    rng.shuffle(clauses)
    joiner = rng.choice((", ", " и ", "; ")) if lang == "ru" else rng.choice((", ", " and ", "; "))
    prefixes = (
        ("Пожалуйста, ", "Давай ", "Нужно внести правки: ", "", "Сделай так: ")
        if lang == "ru"
        else ("Please ", "Let's ", "Update the house: ", "", "Can you ")
    )
    prefix = _pick_template(prefixes, salt, rng)
    text = joiner.join(clauses)
    if not prefix:
        text = text[:1].upper() + text[1:]
    end = "?" if prefix == "Can you " else "."
    return f"{prefix}{text}{end}"


def _edit_reply(clauses: list[str], lang: LangKind, rng: random.Random) -> str:
    summary = "; ".join(clauses)
    if lang == "ru":
        return rng.choice((f"Применено: {summary}.", f"Обновил фасад: {summary}."))
    return rng.choice((f"Applied changes: {summary}.", f"Updated facade: {summary}."))


def _sample_unsupported(
    slot_num: int, lang: LangKind, rng: random.Random
) -> tuple[list[str], list[str]]:
    first = UNSUPPORTED_FEATURES[slot_num % len(UNSUPPORTED_FEATURES)]
    picked = (
        [first, rng.choice([f for f in UNSUPPORTED_FEATURES if f[0] != first[0]])]
        if rng.random() < 0.45
        else [first]
    )
    lang_idx = 0 if lang == "ru" else 1
    labels = [item[0] for item in picked]
    phrases = [rng.choice(item[lang_idx + 1]) for item in picked]
    return labels, phrases


def _gen_unsupported(
    rec_id: str, lang: LangKind, slot_num: int, ctx: _GenContext, salt: int
) -> CorpusRecord:
    state = _make_state(ctx.rng.choice(ctx.styles), ctx)
    labels, phrases = _sample_unsupported(slot_num, lang, ctx.rng)
    prompt = _compose_unsupported_prompt(phrases, lang, ctx.rng, salt)
    reply = _unsupported_reply(labels, lang)
    response = Step1Response.model_validate({"unsupported": labels, "reply": reply})
    return CorpusRecord(rec_id, "unsupported", lang, state, prompt, response)


def _gen_mixed(
    rec_id: str, lang: LangKind, slot_num: int, ctx: _GenContext, salt: int
) -> CorpusRecord:
    labels, unsup_phrases = _sample_unsupported(slot_num + 7, lang, ctx.rng)
    draft = _new_edit_draft(lang, slot_num, ctx)
    op = ctx.rng.choice(("style", "roof", "toggle", "wall_op", "porch", "decor", "color"))
    _run_single_edit_op(op, draft, ctx)
    prompt = _compose_mixed_prompt(draft.clauses, unsup_phrases, lang, ctx.rng, salt)
    reply = _edit_reply(draft.clauses, lang, ctx.rng) + " " + _unsupported_reply(labels, lang)
    response = _build_edit_response(draft, reply, unsupported=labels)
    return CorpusRecord(rec_id, "mixed", lang, draft.state, prompt, response)


def _compose_unsupported_prompt(
    phrases: list[str], lang: LangKind, rng: random.Random, salt: int
) -> str:
    joined = (" и " if lang == "ru" else " and ").join(phrases)
    if lang == "ru":
        tail = rng.choice(("", " со стороны двора", " на главном фасаде", " к этому дому"))
        templates = (
            f"Добавь к дому {joined}{tail}.",
            f"Можно пристроить {joined}{tail}?",
            f"Хочу видеть на фасаде {joined}{tail}.",
            f"Дорисуй, пожалуйста, {joined}{tail}.",
            f"Сделай ещё {joined}{tail} к текущему проекту.",
            f"Очень нужен проект с таким элементом: {joined}{tail}.",
            f"Поставь {joined}{tail}, если движок умеет.",
            f"Давай добавим {joined}{tail} на чертёж.",
        )
    else:
        tail = rng.choice(("", " on the yard side", " on the main facade", " to this project"))
        templates = (
            f"Add {joined}{tail}.",
            f"Can you include {joined}{tail}?",
            f"Please draw {joined}{tail}.",
            f"I would like {joined}{tail}.",
            f"Attach {joined}{tail} to the current building.",
            f"Could we add {joined}{tail}?",
            f"Put {joined}{tail} if supported.",
            f"Let's add {joined}{tail} to the elevation.",
        )
    return _pick_template(templates, salt, rng)


def _compose_mixed_prompt(
    edit_clauses: list[str],
    unsup_phrases: list[str],
    lang: LangKind,
    rng: random.Random,
    salt: int,
) -> str:
    edit_txt = ", ".join(edit_clauses)
    unsup_txt = (" и " if lang == "ru" else " and ").join(unsup_phrases)
    if lang == "ru":
        templates = (
            f"{edit_txt.capitalize()}, а ещё добавь {unsup_txt}.",
            f"Сделай {edit_txt} и пристрой {unsup_txt}.",
            f"Нужно: {edit_txt}; плюс хочу {unsup_txt}.",
            f"Пожалуйста, {edit_txt}, и ещё нужен {unsup_txt}.",
        )
    else:
        templates = (
            f"{edit_txt.capitalize()}, and also add {unsup_txt}.",
            f"Please {edit_txt} and include {unsup_txt}.",
            f"Update: {edit_txt}; also I want {unsup_txt}.",
            f"Can you {edit_txt} plus attach {unsup_txt}?",
        )
    return _pick_template(templates, salt, rng)


def _unsupported_reply(labels: list[str], lang: LangKind) -> str:
    joined = ", ".join(labels)
    if lang == "ru":
        return f"Не поддерживается движком: {joined} — не добавлено."
    return f"Unsupported by engine: {joined} — not added."


def validate_corpus(
    train_records: Sequence[CorpusRecord],
    test_records: Sequence[CorpusRecord],
    cfg: Config,
) -> CorpusStats:
    """Строгая валидация train/test корпуса: схема, гармония, покрытие и 0 утечек."""
    all_records = [*train_records, *test_records]
    if not all_records:
        raise ValueError("Корпус пуст: нет записей ни в train, ни в test")

    for rec in all_records:
        _validate_record(rec, cfg)

    _check_leakage(train_records, test_records)
    stats = _collect_stats(train_records, test_records)
    _check_coverage(stats, cfg)
    return stats


def _validate_record(rec: CorpusRecord, cfg: Config) -> None:
    Step1Response.model_validate(rec.response.model_dump())
    if not rec.prompt.strip():
        raise ValueError(f"{rec.id}: пустой prompt")
    if rec.mode == "create" and rec.state is not None:
        raise ValueError(f"{rec.id}: в режиме create поле state должно быть None")
    if rec.mode != "create" and rec.state is None:
        raise ValueError(f"{rec.id}: в режиме {rec.mode} поле state обязательно")
    _validate_mode_contract(rec)
    _validate_patch_values(rec, cfg)


def _validate_mode_contract(rec: CorpusRecord) -> None:
    has_changes = not rec.response.patch.is_empty() or bool(rec.response.wall_ops)
    if rec.mode == "unsupported" and (not rec.response.unsupported or has_changes):
        raise ValueError(f"{rec.id}: unsupported должен иметь отказы и пустые patch/wall_ops")
    if rec.mode == "mixed" and (not rec.response.unsupported or not has_changes):
        raise ValueError(f"{rec.id}: mixed должен сочетать правку и unsupported")


def _validate_patch_values(rec: CorpusRecord, cfg: Config) -> None:
    patch = rec.response.patch
    if patch.style is not None and patch.style not in cfg.styles.styles:
        raise ValueError(f"{rec.id}: неизвестный стиль {patch.style}")
    if (
        patch.environment is not None
        and patch.environment not in cfg.viewer.house3d.environments
    ):
        raise ValueError(f"{rec.id}: неизвестное окружение {patch.environment}")
    if patch.canopy not in (None, NONE_KIND) and patch.canopy not in cfg.derive.canopy:
        raise ValueError(f"{rec.id}: неизвестный козырёк {patch.canopy}")
    _validate_palette_harmony(rec)


def _validate_palette_harmony(rec: CorpusRecord) -> None:
    patch = rec.response.patch
    if not patch.materials:
        return
    palette = {role: mp.color for role, mp in patch.materials.items() if mp.color}
    if PaletteRole.MAIN not in palette or len(palette) < 2:
        return
    got = color_harmony.score(palette, patch.style)
    if got < color_harmony.MIN_SCORE:
        raise ValueError(
            f"{rec.id}: палитра ниже порога гармонии ({got:.3f} < {color_harmony.MIN_SCORE})"
        )


def _check_leakage(
    train_records: Sequence[CorpusRecord],
    test_records: Sequence[CorpusRecord],
) -> None:
    train_keys = {(rec.mode, normalize_prompt(rec.prompt)) for rec in train_records}
    leaks = [
        rec.id
        for rec in test_records
        if (rec.mode, normalize_prompt(rec.prompt)) in train_keys
    ]
    if leaks:
        sample = ", ".join(leaks[:5])
        raise ValueError(
            f"Утечка между train и test ({len(leaks)} совпадений по (mode, prompt)): {sample}"
        )


def _collect_stats(
    train_records: Sequence[CorpusRecord],
    test_records: Sequence[CorpusRecord],
) -> CorpusStats:
    all_records = [*train_records, *test_records]
    modes: Counter[str] = Counter()
    langs: Counter[str] = Counter()
    styles: Counter[str] = Counter()
    roofs: Counter[str] = Counter()
    wall_ops: Counter[str] = Counter()
    environments: Counter[str] = Counter()
    unsupported_records = 0

    for rec in all_records:
        modes[rec.mode] += 1
        langs[rec.lang] += 1
        patch = rec.response.patch
        if patch.style is not None:
            styles[patch.style] += 1
        if patch.roof_kind is not None:
            roofs[patch.roof_kind.value] += 1
        if patch.environment is not None:
            environments[patch.environment] += 1
        for op in rec.response.wall_ops:
            wall_ops[op.kind.value] += 1
        if rec.response.unsupported:
            unsupported_records += 1

    return CorpusStats(
        train_count=len(train_records),
        test_count=len(test_records),
        modes=dict(modes),
        langs=dict(langs),
        styles=dict(styles),
        roofs=dict(roofs),
        wall_ops=dict(wall_ops),
        environments=dict(environments),
        unsupported_records=unsupported_records,
    )


def _check_coverage(stats: CorpusStats, cfg: Config) -> None:
    checks: tuple[tuple[str, set[str], set[str]], ...] = (
        ("стили", set(cfg.styles.styles), set(stats.styles)),
        ("виды крыш", {r.value for r in ALL_ROOFS}, set(stats.roofs)),
        ("wall_ops", {op.value for op in ALL_WALL_OPS}, set(stats.wall_ops)),
        ("режимы", set(ALL_MODES), set(stats.modes)),
    )
    for label, expected, actual in checks:
        missing = sorted(expected - actual)
        if missing:
            raise ValueError(f"Не покрыты {label}: {missing}")
