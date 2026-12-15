"""Типы модуля — сущности спек facade, plan-input и data (openspec/specs/).

Модули обмениваются только этими объектами; каждый сохраняется в JSON.
Координаты — метры; на стене x вдоль стороны от её левого края (если смотреть
снаружи), y вверх от уровня земли.
"""

import math
from enum import StrEnum

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_serializer,
    model_validator,
)

EPS = 1e-6  # допуск сравнения координат, м
MANSARD_UPPER_SHARE = 0.3  # верхний уклон мансардной без своего значения — доля нижнего

Point = tuple[float, float]
Polygon = list[Point]


class Mode(StrEnum):
    WITH_OPENINGS = "with_openings"  # режим 2 «окна из плана»
    BLIND = "blind"                  # режим 1 «глухой куб»


class LlmProvider(StrEnum):
    """Поставщик LLM базового подхода «без дообучения» (config/baselines.toml, [llm.providers]);
    STUB — ответы без сети, для проверки пути до таблицы."""

    CLAUDE = "claude"
    OPENAI = "openai"
    DEEPSEEK = "deepseek"
    STUB = "stub"


class CalibrationRow(StrEnum):
    """Строка калибровки метрик — подмена ответа модели; имя папки и строки таблицы
    (metrics/calibrate.py, metrics/realtest.py)."""

    GENERATOR = "generator"
    RANDOM = "random"
    FOREIGN = "foreign"
    CONSTANT = "constant"
    EMPTY = "empty"


class RunOutcome(StrEnum):
    """Итог прогона на странице «Дома» смотрелки (gf#356): считает сервер по meta.json прогона,
    страница рисует и фильтрует по нему (docs/clean-contour.md, п. 13)."""

    CLEAN = "clean"          # валидатор шага 5 ошибок не нашёл
    DEFECT = "defect"        # ошибки валидатора на листе
    REFUSED = "refused"      # прогон остановлен отказом (план, модель)
    UNCHECKED = "unchecked"  # лист без шага 5 (собран вручную): валидатор не запускался


class DataRole(StrEnum):
    """Роль набора в обучении модели шага 4 (страница «Данные», gf#356)."""

    TRAIN = "train"
    FINETUNE = "finetune"
    EVAL = "eval"


class PlanShape(StrEnum):
    """Форма плана дома в сводке набора: прямоугольник или контур с вырезами и выступами."""

    RECTANGLE = "rectangle"
    OTHER = "other"


class DataAttr(StrEnum):
    """Признак дома в сводке корпуса на странице «Данные» (gf#356): доли по значениям."""

    SIDES = "sides"
    SHAPE = "plan_shape"
    FLOORS = "floors"
    ROOF = "roof"
    WALLS = "walls"
    STYLE = "style"


class RuleDraw(StrEnum):
    """Что рисует картинка правила на странице «Правила» (gf#356): сборку стены «так / не так»
    для каждого вида собирает viewer/rules.py."""

    CORNER = "corner"
    PIER = "pier"
    HEAD_LINE = "head_line"
    DOOR_HEIGHT = "door_height"
    DOOR_SPREAD = "door_spread"
    DOOR_WIDTH = "door_width"
    VERTICAL_AXES = "vertical_axes"
    HEAD_TO_EAVES = "head_to_eaves"


class RuleVariant(StrEnum):
    GOOD = "good"  # так
    BAD = "bad"    # не так


class RuleFrom(StrEnum):
    """Откуда число правила: допуск шага 5 (checks.toml) или параметр правила свода."""

    CHECKS = "checks"
    GUIDELINE = "guideline"


class Refusal(StrEnum):
    """Код отказа, который доходит до человека: в ответе смотрелки (`detail.code`), в
    meta.json прогона и в ответе модели строки realtest («refusal»). Текст — REFUSAL_TEXT;
    разные причины — разные коды (docs/clean-contour.md, п. 6, 17)."""

    PLAN_REJECTED = "plan_rejected"            # план не читается или дефектен (PlanError)
    MODEL_NO_ANSWER = "model_no_answer"        # за все попытки ни одного годного ответа
    MODEL_MISSING = "model_missing"            # нет чекпойнта
    MODEL_MISMATCH = "model_mismatch"          # модель учили на другой записи токенов
    HOUSE_OUT_OF_MODEL = "house_out_of_model"  # дом модель не прочтёт: стаб, окно, словарь
    HOUSE_NOT_BUILT = "house_not_built"        # 3D: контур не собирается в дом
    SHEET_PARTS_STALE = "sheet_parts_stale"    # у листа номера частей от другого разбиения контура
    LLM_UNAVAILABLE = "llm_unavailable"        # LLM-базовый подход: нет библиотеки или ключа
    INVALID_REQUEST = "invalid_request"        # запрос не прошёл проверку схемы
    NO_PLAN = "no_plan"
    NO_RUN = "no_run"
    NO_SHEET = "no_sheet"                      # у прогона нет листа фасадов
    NO_PDF_BROWSER = "no_pdf_browser"          # лист АР не во что напечатать: нет Chrome
    PDF_FAILED = "pdf_failed"                  # браузер есть, а PDF не собрался
    NO_SAMPLE = "no_sample"
    NO_CATALOG_ITEM = "no_catalog_item"        # каталог: нет такого раздела или вида
    NO_RULE = "no_rule"                        # страница «Правила»: нет такого правила
    CATALOG_NOT_DRAWN = "catalog_not_drawn"    # каталог: вид в конфиге, образец с ним не строится
    NO_REVIEW = "no_review"                    # смотрелка запущена без --review
    NO_REVIEW_ITEM = "no_review_item"          # нет дома, места или листа проверки
    NO_STUDY = "no_study"                      # опыт с оценками людей не собран (gf#389)
    NO_STUDY_ITEM = "no_study_item"            # нет такой пары, листа или оценщика в опыте
    BAD_STUDY = "bad_study"                    # файл опыта (манифест, голоса) не читается
    NO_MARKUP_HOUSE = "no_markup_house"        # страница правки: нет такого дома в очереди
    NO_MARKUP_SHEET = "no_markup_sheet"        # страница правки: у дома нет листа или страницы
    BAD_MARKUP_EDIT = "bad_markup_edit"        # правка не складывается в разметку
    BAD_CHECK_STEP = "bad_check_step"          # решение о доме вне таблицы переходов
    BAD_CHECK_STATE = "bad_check_state"        # файл очереди не читается или не сходится с папкой


REFUSAL_TEXT = {
    Refusal.PLAN_REJECTED: "план отклонён",
    Refusal.MODEL_NO_ANSWER: "модель не ответила",
    Refusal.MODEL_MISSING: "модели нет",
    Refusal.MODEL_MISMATCH: "модель не подходит к записи токенов",
    Refusal.HOUSE_OUT_OF_MODEL: "дом модели не по силам",
    Refusal.HOUSE_NOT_BUILT: "дом не собрать по контуру",
    Refusal.SHEET_PARTS_STALE: "лист собран другим разбиением контура на части",
    Refusal.LLM_UNAVAILABLE: "LLM недоступна",
    Refusal.INVALID_REQUEST: "запрос не прошёл проверку",
    Refusal.NO_PLAN: "нет плана",
    Refusal.NO_RUN: "нет прогона",
    Refusal.NO_SHEET: "у прогона нет листа фасадов",
    Refusal.NO_PDF_BROWSER: "нет браузера для печати PDF",
    Refusal.PDF_FAILED: "PDF листа не собрался",
    Refusal.NO_SAMPLE: "нет примера",
    Refusal.NO_CATALOG_ITEM: "нет в каталоге",
    Refusal.NO_RULE: "нет такого правила",
    Refusal.CATALOG_NOT_DRAWN: "образец с таким видом не строится",
    Refusal.NO_REVIEW: "проверка не включена: genfacade serve --review <папка realtest>",
    Refusal.NO_REVIEW_ITEM: "нет в проверке",
    Refusal.NO_STUDY: "опыт с оценками людей не собран: python3 tools/human_study.py build",
    Refusal.NO_STUDY_ITEM: "нет такого листа или пары в опыте",
    Refusal.BAD_STUDY: "файл опыта не читается",
    Refusal.NO_MARKUP_HOUSE: "нет дома в очереди разметки",
    Refusal.NO_MARKUP_SHEET: "у дома нет листа",
    Refusal.BAD_MARKUP_EDIT: "правка не складывается в разметку",
    Refusal.BAD_CHECK_STEP: "так решить о доме нельзя",
    Refusal.BAD_CHECK_STATE: "файл очереди разметки повреждён",
}


class CheckState(StrEnum):
    """Проверка дома хозяином на странице правки разметки (gf#348): хранимое поле очереди,
    а не вывод из наличия файла. Переходы — viewer/markup_queue.py."""

    UNCHECKED = "unchecked"  # автоматика разметила, человек ещё не смотрел
    GOOD = "good"            # посмотрел, правок нет
    EDITED = "edited"        # посмотрел и поправил, правка записана в разметку
    REJECTED = "rejected"    # дом негоден для набора; причина — RejectReason


class LevelKind(StrEnum):
    """Горизонтальная линия вида, которую тянут на странице правки (gf#348)."""

    GROUND = "ground"   # земля: задаёт цоколь дома
    FLOOR = "floor"     # чистый пол первого этажа: свой у каждого вида
    TOP = "top"         # верх этажа (последний — карниз): задаёт высоту этажа дома


class MarkKind(StrEnum):
    """Отметка на виде стены, которую ставят на странице правки (gf#470): поле `Markup` с тем же
    именем во множественном числе — `chimneys`, `skylights`, `dormers`, `porch_roofs`."""

    CHIMNEY = "chimney"        # труба: центр x
    SKYLIGHT = "skylight"      # мансардное окно: рамка
    DORMER = "dormer"          # слуховое окно: отрезок по x
    PORCH_ROOF = "porch_roof"  # крыльцо под кровлей: рамка


class MarkShape(StrEnum):
    """Как отметку ставят пальцем: касание, отрезок по x или рамка."""

    POINT = "point"
    SPAN = "span"
    BOX = "box"


class RejectReason(StrEnum):
    """Почему дом негоден (закрытый список; текст — config/viewer.toml, [markup.labels.reason])."""

    NO_FACADES = "no_facades"      # на листах нет четырёх читаемых фасадов
    BAD_SCALE = "bad_scale"        # масштаб вида не определить
    COMPLEX = "complex"            # форма дома не по силам модулю
    BAD_DRAWING = "bad_drawing"    # чертёж нечитаем или искажён
    OTHER = "other"


class Refused(ValueError):
    """Отказ с кодом из Refusal; текст исключения — подробность к тексту кода."""

    def __init__(self, code: Refusal, detail: str):
        super().__init__(detail)
        self.code = code

    def record(self) -> dict:
        """Отказ в JSON — одинаково в ответе API, meta.json и ответе модели."""
        return refusal_record(self.code, str(self))


def refusal_record(code: Refusal, detail: str | list[str]) -> dict:
    return {"code": code, "text": REFUSAL_TEXT[code], "detail": detail}


class ElementClass(StrEnum):
    """11 классов объектов CMP + классы коттеджей (спека facade, «Элемент», класс)."""

    WINDOW = "window"
    PILLAR = "pillar"
    SILL = "sill"
    BLIND = "blind"
    DECO = "deco"
    CORNICE = "cornice"
    BALCONY = "balcony"
    MOLDING = "molding"
    SHOP = "shop"
    FACADE = "facade"
    DOOR = "door"
    GARAGE_DOOR = "garage_door"
    PORCH = "porch"
    CHIMNEY = "chimney"
    CANOPY = "canopy"


OPENINGS = (ElementClass.WINDOW, ElementClass.DOOR, ElementClass.GARAGE_DOOR)  # проёмы стены


class BuildingType(StrEnum):
    COTTAGE = "cottage"
    APARTMENT = "apartment"


class RoofKind(StrEnum):
    """Вид крыши дома (gf#320): скаты строит код развёртки (roof.py), модель ставит элементы
    стены до карниза."""

    FLAT = "flat"
    GABLE = "gable"  # двускатная: скаты от длинных сторон, фронтоны на коротких
    HIP = "hip"      # вальмовая: скаты от всех сторон
    SHED = "shed"    # односкатная: скат от одной длинной стороны вверх к другой
    MANSARD = "mansard"    # мансардная (ломаная): крутой нижний скат, перелом, пологий верхний
    HALF_HIP = "half_hip"  # полувальмовая: усечённый щипец на торце и малая вальма над ним


class PorchKind(StrEnum):
    """Вид кровли навеса на столбах (gf#472): своя кровля вида `RoofKind` или продолжение крыши
    дома (`main`, хозяин 14.11: навес — не обязательно отдельная крыша, как у st-100804)."""

    FLAT = "flat"
    GABLE = "gable"  # фронтон наружу: конёк поперёк стены, скаты влево и вправо
    HIP = "hip"      # трёхскатная вальма: два боковых ската и передний вальмовый
    SHED = "shed"
    MAIN = "main"    # кровля части дома у этой стены, продолженная за стену


class StairsSide(StrEnum):
    """Сторона спуска ступеней с настила навеса (gf#472): `auto` — по разметке `porch` или двери
    спереди; `none` — без ступеней; `front`/`left`/`right` — спереди, слева или справа."""

    AUTO = "auto"
    NONE = "none"
    FRONT = "front"
    LEFT = "left"
    RIGHT = "right"


class ColumnStyle(StrEnum):
    """Вид колонны террасы (gf#539): облик столба навеса; умолчания стилей — styles.toml.
    Геометрию считает код (`porch_roofs.py`), модель шага 4 вид не выбирает."""

    CLASSIC = "classic"      # белая колонна с базой и капителью
    TIMBER = "timber"        # деревянный брус с диагональными подкосами
    CRAFTSMAN = "craftsman"  # сужающийся столб на каменном/кирпичном постаменте
    STEEL = "steel"          # тонкая тёмная металлическая стойка


class RailingStyle(StrEnum):
    """Вид ограждения террасы (gf#539): `railing = true` у навеса — каким он нарисован."""

    BALUSTERS = "balusters"  # классические вертикальные балясины
    CROSS = "cross"          # деревянные крестовые Х-образные
    VERTICAL = "vertical"    # частые вертикальные рейки
    GLASS = "glass"          # стеклянный экран в тонкой тёмной раме


class WallDecorKind(StrEnum):
    """Стилевой декор стены (gf#542): настройка стиля в styles.toml, геометрию считает код
    (`render/decor.py`), модель шага 4 вид декора не выбирает."""

    NONE = "none"
    HALF_TIMBER = "half_timber"  # сетка тёмных балок по светлой стене: стойки, ригели, укосины
    QUOINS = "quoins"            # угловой руст: чередующиеся камни по краям стены
    PILASTERS = "pilasters"      # пилястры с базой и капителью по краям стены


class GroundCover(StrEnum):
    """Покрытие земли в окружении 3D-презентации (gf#560): цвет — настройка среды, вид —
    рисунок процедурной текстуры (`viewer/static/house3d_scene.js`)."""

    LAWN = "lawn"              # ухоженный газон
    DARK_LAWN = "dark_lawn"    # тёмный газон модерна
    SNOW = "snow"              # снежная поляна
    MEADOW = "meadow"          # дикий луг с разнотравьем
    FOREST = "forest"          # хвойная поляна с иглами
    STEPPE = "steppe"          # золотисто-оливковая равнина
    DRY = "dry"                # сухой южный грунт


class Surface(StrEnum):
    """Покрытие дорожки и отмостки в окружении 3D-презентации (gf#560)."""

    PAVING = "paving"          # светлая брусчатка
    CONCRETE = "concrete"      # крупные бетонные плиты
    FLAGSTONE = "flagstone"    # природный плитняк
    GRAVEL = "gravel"          # гравий и щебень
    WOOD = "wood"              # деревянный настил
    BRICK = "brick"            # тёплая плитка «кирпичик»
    COBBLE = "cobble"          # булыжник
    TERRACOTTA = "terracotta"  # терракотовая плитка


class TreeKind(StrEnum):
    """Вид дерева в окружении 3D-презентации (gf#560): геометрию строит просмотр."""

    SPRUCE = "spruce"            # ель
    SNOW_SPRUCE = "snow_spruce"  # ель с белыми заснеженными ярусами
    BIRCH = "birch"              # берёза: белый ствол с тёмными полосками
    PINE = "pine"                # сосна: высокий рыжеватый ствол и шапка хвои
    BROADLEAF = "broadleaf"      # раскидистый дуб или клён
    CYPRESS = "cypress"          # высокий узкий стройный кипарис


class HedgeKind(StrEnum):
    """Кусты окружения (gf#560): стриженные шары у дома или живая изгородь вдоль дорожки."""

    NONE = "none"
    BALLS = "balls"  # кусты-шары у цоколя и по углам
    HEDGE = "hedge"  # низкая стриженная изгородь вдоль дорожки


class DeckMaterial(StrEnum):
    """Материал настила террасы (gf#539): террасная доска, камень/плитка или бетон."""

    WOOD = "wood"
    STONE = "stone"
    CONCRETE = "concrete"


class Facing(StrEnum):
    """Сторона плана по наружной нормали стены, оси плана (y — вверх): куда спускается скат
    крыши (gf#431, `facade: Направление ската`)."""

    X_PLUS = "+x"
    X_MINUS = "-x"
    Y_PLUS = "+y"
    Y_MINUS = "-y"

    @property
    def normal(self) -> Point:
        return FACING_NORMAL[self]

    @classmethod
    def of(cls, normal: Point) -> "Facing":
        """Ближайшая сторона плана к нормали стены."""
        return max(cls, key=lambda f: f.normal[0] * normal[0] + f.normal[1] * normal[1])


FACING_NORMAL: dict[Facing, Point] = {Facing.X_PLUS: (1.0, 0.0), Facing.X_MINUS: (-1.0, 0.0),
                                      Facing.Y_PLUS: (0.0, 1.0), Facing.Y_MINUS: (0.0, -1.0)}
# Виды крыши, у которых есть направление: у вальмовой скаты от всех стен, у плоской их нет.
DIRECTED_ROOFS = frozenset({RoofKind.GABLE, RoofKind.SHED})


class WorldSide(StrEnum):
    """Сторона света по наружной нормали стены для ведомости WWR (gf#528). План севера не знает:
    сторона входа — юг, остальные — по протоколу обхода контура (viewer/samples.ORIENTATIONS)."""

    SOUTH = "Юг"
    EAST = "Восток"
    NORTH = "Север"
    WEST = "Запад"

    @property
    def normal(self) -> Point:
        return WORLD_NORMAL[self]

    @classmethod
    def of(cls, normal: Point) -> "WorldSide":
        """Ближайшая сторона света к наружной нормали стены."""
        return max(cls, key=lambda s: s.normal[0] * normal[0] + s.normal[1] * normal[1])


WORLD_NORMAL: dict[WorldSide, Point] = {WorldSide.SOUTH: (0.0, -1.0), WorldSide.EAST: (1.0, 0.0),
                                        WorldSide.NORTH: (0.0, 1.0), WorldSide.WEST: (-1.0, 0.0)}


class OpeningKind(StrEnum):
    """Проём плана (спека plan-input, «Проём плана», вид)."""

    WINDOW = "window"
    DOOR = "door"
    ENTRANCE = "entrance"


# Виды проёма плана, которые на фасаде — дверь. Набор явный, а не «всё, что не окно»: новый вид
# проёма не должен молча попасть в двери — тест в test_schema.py падает, пока вид не разнесён.
DOOR_OPENING_KINDS = frozenset({OpeningKind.DOOR, OpeningKind.ENTRANCE})
# Класс проёма стены → вид проёма плана (вход — одна из дверей, его выбирает сторона отдельно).
PLAN_KIND = {
    ElementClass.WINDOW: OpeningKind.WINDOW,
    ElementClass.DOOR: OpeningKind.DOOR,
    ElementClass.GARAGE_DOOR: OpeningKind.DOOR,
}
# Классы проёмов стены, которые на плане — дверь: из двух таблиц выше, а не вторым списком.
DOOR_CLASSES = tuple(c for c in OPENINGS if PLAN_KIND[c] in DOOR_OPENING_KINDS)


class Source(StrEnum):
    """Откуда данные: система, выдавшая план (Plan.source), и датасет примера (Sample.source)."""

    GENPLAN = "genplan"
    MKD = "mkd"
    SYNTHETIC = "synthetic"
    BUILDINGNET = "buildingnet"
    BIO = "bio"
    MANUAL = "manual"
    CMP = "cmp"
    HZNU = "hznu"
    LOD3 = "lod3"
    LSAA = "lsaa"


class Split(StrEnum):
    TRAIN = "train"
    VAL = "val"
    TEST = "test"


class Device(StrEnum):
    """Где учить модель (config/train.toml): auto — GPU, если PyTorch его видит."""

    AUTO = "auto"
    CUDA = "cuda"
    CPU = "cpu"


class Placement(StrEnum):
    """Как синтетика ставит проёмы (config/synthetic.toml, [openings]): rules — по правилам
    генератора, random — случайно в допустимых пределах (gf#217: формат ответа учим на синтетике,
    расстановку — на реальных домах)."""

    RULES = "rules"
    RANDOM = "random"


class ContourKind(StrEnum):
    """Вид контура синтетического дома (config/synthetic.toml, [contours], `data: Ступени данных`):
    прямоугольник — ступень 1, остальные — ступень 3."""

    RECT = "rectangle"
    L = "l"          # прямоугольник с вырезанным углом
    T = "t"          # перекладина с ножкой посередине
    U = "u"          # прямоугольник с вырезом посередине стороны
    ANNEX = "annex"  # пристройка не вровень с углами
    BAY = "bay"      # эркер: мелкая пристройка без перегородки


class HouseScore(StrEnum):
    """Оценка правдоподобия одного дома (`metrics.realism.house_scores`, gf#245): density — стены
    дома в шарах эталонных стен по всем признакам сразу; marginal — по каждому признаку отдельно."""

    DENSITY = "density"
    MARGINAL = "marginal"


class TextKind(StrEnum):
    """Как получено описание дома (`data: Описания из разметки`)."""

    TEMPLATE = "template"
    PARAPHRASE = "paraphrase"
    MANUAL = "manual"


class VariantKind(StrEnum):
    """Вид проёма (спека facade, «Элемент», вариант). У двери — `DOOR_KINDS`, а дверь без варианта
    — глухая; остальные — виды окна. Форма окна, если она не прямоугольник, — тоже вид (gf#319):
    рамка остаётся прямоугольником, контур по ней считает window_shape.py."""

    REGULAR = "regular"
    PANORAMIC = "panoramic"
    CORNER = "corner"
    STRIP = "strip"
    GLAZED = "glazed"    # дверь со стеклом в полотне
    TRANSOM = "transom"  # дверь с остеклённой фрамугой над полотном, в высоте элемента
    SLOPE = "slope"      # окно во фронтоне с верхом по скату: трапеция, пятиугольник у конька
    ARCH = "arch"        # окно с полукруглым верхом
    OVAL = "oval"        # круглое или овальное окно, вписанное в рамку


DOOR_KINDS = (VariantKind.GLAZED, VariantKind.TRANSOM)


class WindowGrid(StrEnum):
    """Схема переплёта окна (`facade: Элемент — класс и прямоугольник`, gf#511): рисунок линий
    поверх стекла; без схемы (None) рисуется прежняя сетка `cols × rows`."""

    NONE = "none"            # без линий
    CASEMENT = "casement"    # только вертикали створок
    COLONIAL = "colonial"    # равномерная сетка
    CRAFTSMAN = "craftsman"  # горизонталь и вертикали в верхней трети
    PRAIRIE = "prairie"      # рамка по периметру, свободный центр
    ARCH_FAN = "arch_fan"    # горизонталь основания и веер лучей вверх
    TRANSOM = "transom"      # верхняя фрамуга, вертикали ниже


class FixedField(StrEnum):
    """Поле элемента, заданное условием, а не моделью."""

    X = "x_m"
    W = "w_m"


class ZoneRole(StrEnum):
    PLINTH = "plinth"
    MAIN = "main"
    ACCENT = "accent"
    BAND = "band"


class PaletteRole(StrEnum):
    """Роль материала в палитре дома: так же названы материалы (`Material.id`) у стаба шага 1
    и у синтетики (`generation: Стаб шага 1`)."""

    MAIN = "main"
    PLINTH = "plinth"
    ACCENT = "accent"
    TRIM = "trim"
    ROOF = "roof"


class FinishRole(StrEnum):
    """Строка ведомости отделки фасадов (gf#528, ГОСТ 21.501 форма 9): зоны стены и кровля."""

    MAIN = "main"
    ACCENT = "accent"
    PLINTH = "plinth"
    ROOF = "roof"


class Severity(StrEnum):
    ERROR = "error"
    WARNING = "warning"


class Rule(StrEnum):
    """Правила валидатора (`evaluation: Ошибки геометрии`); что проверяет каждое — validate.py."""

    SVG_PARSE = "svg_parse"
    OUTSIDE = "outside"
    OVERLAP = "overlap"
    FORBIDDEN = "forbidden"
    PLAN_FORBIDDEN = "plan_forbidden"  # окно плана в запретной зоне — предупреждение (gf#156)
    PLAN_OPENING = "plan_opening"
    CORNER = "corner"
    FLOOR_ALIGN = "floor_align"
    AXIS_ALIGN = "axis_align"
    # геометрический брак листа (gf#242): validate.DEFECTS
    DOOR_LOW = "door_low"          # дверь ниже нормы свода
    PANES = "panes"                # ячейка стекла окна уже или ниже нормы (gf#413)
    CORNICE = "cornice"            # карниз на проёме или его выводимом элементе
    FINISH = "finish"              # часть стены без отделки, зона обрывается посреди стены
    ROOF_FLAT = "roof_flat"        # скатная крыша не строится над этим контуром (gf#320)
    SLOPE = "slope"                # окно во фронтоне ближе отступа к скату (gf#321)


class Trim(StrEnum):
    """Выводимый элемент проёма (`facade: Состав фасада по уровням`, gf#212): модель ставит у
    проёма только признак, прямоугольник считает код (derive.py) по виду дома и своду правил."""

    SILL = "sill"          # подоконник под окном
    CASING = "casing"      # наличник по бокам и сверху окна
    SHUTTERS = "shutters"  # пара ставен по бокам окна
    CANOPY = "canopy"      # козырёк над дверью


DEFAULT_DOOR = "plain"  # вид полотна двери по умолчанию — запись config/derive.toml
NONE_KIND = "none"  # вида у дома нет; остальные виды — записи config/derive.toml


class SillShape(StrEnum):
    """Рисунок подоконника на листе и форма в 3D; вид дома выбирает форму и размеры записью
    config/derive.toml (gf#318)."""

    SHELF = "shelf"  # тонкая полка
    WEDGE = "wedge"  # плита с отливом: уклон наружу


class CasingShape(StrEnum):
    """Рисунок наличника: рамка по бокам и сверху окна, сверху — сандрик."""

    FRAME = "frame"
    PEDIMENT = "pediment"  # треугольный сандрик над рамкой
    SEGMENT = "segment"    # сегментный (дуга) сандрик над рамкой


class ShutterShape(StrEnum):
    """Рисунок створки ставни; ширину створки задаёт окно, а не вид."""

    PANEL = "panel"        # две филёнки
    LOUVER = "louver"      # жалюзи: планки через шаг
    BOARD = "board"        # дощатые: вертикальные доски
    BATTEN_Z = "batten_z"  # доски на двух планках с диагональю


class CanopyShape(StrEnum):
    """Рисунок и форма козырька над дверью."""

    SLAB = "slab"        # плита с уклоном от стены
    GABLE = "gable"      # двускатный: фронтон наружу
    BRACKET = "bracket"  # плита на двух кронштейнах
    ARCHED = "arched"    # арочный: свод дугой
    POSTS = "posts"      # навес на двух столбах до пола двери


class DoorShape(StrEnum):
    """Рисунок полотна двери; остекление (стекло, фрамуга) выбирает модель, не вид дома."""

    PLAIN = "plain"            # гладкое полотно
    PANELS = "panels"          # филёнки в полотне
    DOUBLE = "double"          # двупольная: шов по центру, филёнки на каждом поле
    SIDELIGHTS = "sidelights"  # боковые стёкла по краям проёма
    CRAFTSMAN_GLASS = "craftsman_glass"  # верхняя рама 3-over-1, полочка, филёнки снизу
    MODERN_STRIP = "modern_strip"        # узкая вертикальная секция
    SCANDI_TOP_GLASS = "scandi_top_glass"  # верхняя прямоугольная оправа
    ARCHED_PLANK = "arched_plank"        # арочный верх, вертикальные доски, малая оправа
    COLONIAL_TRANSOM = "colonial_transom"  # боковые оправы, рама фрамуги, филёнки


class GuidelineCheck(StrEnum):
    """Вид проверки правила фасада из свода (config/guidelines.toml, gf#209); что считает каждый —
    guidelines.py. none — правило по прямоугольникам фасада не проверяется."""

    NONE = "none"
    ASPECT = "aspect"
    SIZE_ROW = "size_row"
    MODULE = "module"
    SILL_HEIGHT = "sill_height"
    HEAD_HEIGHT = "head_height"
    HEAD_LINE = "head_line"
    VERTICAL_AXES = "vertical_axes"
    CORNER_DISTANCE = "corner_distance"
    PIER_MIN = "pier_min"
    OPENING_SHARE = "opening_share"
    FLOOR_OPENING_WIDTH = "floor_opening_width"
    WINDOW_TYPES = "window_types"
    DOOR_SIZE = "door_size"
    DOOR_HEIGHT = "door_height"
    DOOR_HEAD_LINE = "door_head_line"
    SILL_UNDER_WINDOW = "sill_under_window"
    CANOPY_OVER_ENTRANCE = "canopy_over_entrance"
    SHUTTER_WIDTH = "shutter_width"
    PLINTH_HEIGHT = "plinth_height"
    FLOOR_HEIGHT = "floor_height"
    LIGHT_RATIO = "light_ratio"
    HEAD_TO_EAVES = "head_to_eaves"
    LOWER_NOT_SMALLER = "lower_not_smaller"
    SYMMETRY = "symmetry"


class Region(StrEnum):
    """К каким домам применимо правило свода: ИЖС и МКД России, США, Европа, все."""

    RU_IZHS = "ru-izhs"
    RU_MKD = "ru-mkd"
    US = "us"
    EU = "eu"
    ALL = "all"


class GuidelineUse(StrEnum):
    """Куда включено правило свода; включает хозяин после замера (gf#209)."""

    METRIC = "metric"        # метрика правдоподобия, gf#210
    GUARD = "guard"          # страж при генерации и генератор синтетики, gf#213, gf#211
    VALIDATE = "validate"    # браковка валидатором шага 5, gf#242
    # synthetic, derive, train убраны (gf#293): никто их не читал — синтетика берёт guard,
    # вывод элементов (gf#212) — код шага 5; значение в конфиге без читателя молча не работало


class Model(BaseModel):
    # Опечатка в имени поля в JSON, написанном руками, должна падать, а не теряться молча.
    model_config = ConfigDict(extra="forbid")


class Material(Model):
    """Материал палитры дома: зоны и элементы ссылаются на него по `id`."""

    id: str
    kind: str  # вид из библиотеки материалов (config/library.toml)
    color: str | None = None  # #rrggbb; нет — цвет вида из библиотеки


class Roof(Model):
    kind: RoofKind
    material: str | None = None  # покрытие из палитры
    pitch_deg: float = Field(default=0.0, ge=0, lt=90)  # уклон ската; у плоской — 0
    # Мансардная (gf#543): уклон верхнего ската; нет — доля нижнего (`MANSARD_UPPER_SHARE`).
    upper_pitch_deg: float | None = Field(default=None, gt=0, lt=90)
    # Мансардная: доля полупролёта от карниза до перелома (0…1). Полувальмовая: доля полупролёта,
    # срезанная вальмой на торце (0…1).
    break_frac: float = Field(default=0.45, gt=0, lt=1)
    hip_frac: float = Field(default=0.4, gt=0, lt=1)
    overhang_m: float = Field(default=0.0, ge=0)        # свес карнизный: за стену со скатом
    # Свес фронтонный: за стену без ската (щипец, торец). Нет — равен карнизному (gf#451).
    gable_overhang_m: float | None = Field(default=None, ge=0)
    # Куда спускается скат: у односкатной — низ, у двускатной — одна из карнизных стен (gf#431).
    # Пусто — правило вида (`roof._eave_sides`): двускатная — карнизы на длинных стенах.
    down_to: Facing | None = None
    # Единая кровля по внешнему габариту плана: для домов с нишами/вырезами под крыльцо (gf#472).
    unified: bool = False

    @property
    def gable_overhang(self) -> float:
        """Фронтонный свес с учётом «нет — как карнизный»."""
        return self.overhang_m if self.gable_overhang_m is None else self.gable_overhang_m

    @property
    def reach(self) -> float:
        """Наибольший свес."""
        return max(self.overhang_m, self.gable_overhang)

    @model_validator(mode="after")
    def _check_pitch(self) -> "Roof":
        if (self.kind is RoofKind.FLAT) != (self.pitch_deg == 0):
            raise ValueError(f"крыша {self.kind}: уклон {self.pitch_deg}° — у плоской 0, "
                             "у скатной больше")
        if self.kind is RoofKind.MANSARD and self.upper_pitch_deg is not None \
                and self.upper_pitch_deg >= self.pitch_deg:
            raise ValueError(f"мансардная: верхний скат {self.upper_pitch_deg}° не положе "
                             f"нижнего {self.pitch_deg}°")
        if self.down_to is not None and self.kind not in DIRECTED_ROOFS:
            raise ValueError(f"крыша {self.kind}: направления ската у неё нет")
        return self

    @property
    def upper_rise(self) -> float:
        """Рост верхнего ската мансардной на метр; своего уклона нет — доля нижнего."""
        deg = self.upper_pitch_deg if self.upper_pitch_deg is not None \
            else self.pitch_deg * MANSARD_UPPER_SHARE
        return math.tan(math.radians(deg))


class DormerRoof(StrEnum):
    """Крыша дормера (gf#457, `facade: Слуховое окно`)."""

    GABLE = "gable"  # двускатная: щипец над лицом
    SHED = "shed"    # односкатная


class ChimneySpot(Model):
    """Место дымовой трубы на кровле главной части (gf#454, gf#471, `facade: Дымовая труба`).

    along — доля длины конька от его начала: конца, ближнего к углу 0 контура части
    (`roof_items.ridge`); меньше 0 и больше 1 — на вальме за торцом конька. Конька нет или он
    короче `roof_items.POINT_RIDGE_M` (шатёр) — along в метрах вдоль оси длинной стороны части от
    вершины. across_m — отступ центра от конька (оси) в метрах со знаком: положительный — влево
    от направления «от начала к концу» в плане (нормаль (−uy, ux)), отрицательный — вправо,
    0 — на коньке. У плоской крыши «конёк» — ось главной части вдоль её длинной стороны на высоте
    кровли (`roof_items.site`)."""

    along: float
    across_m: float = 0.0


class Dormer(Model):
    """Слуховое окно на карнизном скате главной части дома (gf#457, `facade: Слуховое окно`).

    facing — скат, к которому спускается: сторона плана по наружной нормали его карнизной стены.
    at — место на скате: доля длины карнизной стены от её левого края, как стена видна снаружи
    (так же отсчитывается x на листе), середина лица дормера; width_m — ширина лица."""

    facing: Facing
    at: float = Field(ge=0, le=1)
    width_m: float = Field(gt=0)
    roof: DormerRoof


class PorchRoof(Model):
    """Навес на столбах над крыльцом или террасой (gf#472, `facade: Навес на столбах`).

    side — сторона листа; x_m — края отрезка вдоль стены, как стена видна снаружи (от левого
    края), метры; depth_m — вынос от стены наружу; bottom_m и top_m — низ и верх кровли над
    землёй (`porch_roofs.py`: что из них где); kind — вид кровли (вальмовая строится двускатной;
    `main` — продолжение крыши дома);
    posts — число столбов на наружном крае; post_x_m — их центры вдоль стены, если разметка их
    показывает (тогда число — по ним)."""

    side: int = Field(ge=0)
    x_m: tuple[float, float]
    depth_m: float = Field(gt=0)
    bottom_m: float = Field(gt=0)
    top_m: float
    kind: PorchKind
    posts: int = Field(ge=0)
    post_x_m: list[float] = []  # центры столбов по `pillar` вида, как x_m; нет — равномерно
    stairs: StairsSide = StairsSide.AUTO  # куда спускаются ступени настила
    open_gable: bool = False  # двускатный навес без глухой стены-фронтона на торце
    wing_walls: bool = False  # продолжение боковых стен вместо столбов
    railing: bool = False  # ограждение по периметру настила между столбами
    # Вид террасы (gf#539): колонны, перила и настил. Нет — умолчания стиля дома
    # (`StyleTable.porch`); старые файлы разметки без полей читаются как раньше.
    column_style: ColumnStyle | None = None
    railing_style: RailingStyle | None = None
    deck_material: DeckMaterial | None = None

    @model_validator(mode="after")
    def _check(self) -> "PorchRoof":
        if self.x_m[1] <= self.x_m[0]:
            raise ValueError(f"x_m: края {self.x_m} не по возрастанию")
        if self.top_m <= self.bottom_m:
            raise ValueError(f"top_m {self.top_m} не выше bottom_m {self.bottom_m}")
        return self


class HouseTrim(Model):
    """Виды выводимых элементов дома — одни на все стены (`facade: Общие параметры дома`): у проёма
    модель решает только, есть ли элемент (Trim), а вид — дома. Вид — имя записи
    config/derive.toml (открытый набор: новый вид — запись, а не правка кода и не переобучение,
    gf#318); none — элемента у дома нет. Дверь: рисунок полотна — вид дома, остекление — модель."""

    sill: str = NONE_KIND
    casing: str = NONE_KIND
    shutters: str = NONE_KIND
    canopy: str = NONE_KIND
    door: str = DEFAULT_DOOR

    def kind(self, trim: Trim) -> str:
        return getattr(self, trim)

    def has(self, trim: Trim) -> bool:
        """У дома такие элементы бывают: вид не none."""
        return self.kind(trim) != NONE_KIND


class LayoutHints(Model):
    """Пожелания к раскладке. None оставляет выбор профилю стиля."""

    glazing_density: float | None = Field(default=None, ge=0, le=1)
    front_symmetry: bool | None = None
    window_grid: WindowGrid | None = None


class HouseSpec(LayoutHints):
    """Параметры, общие для всех сторон дома (`facade: Общие параметры дома`)."""

    building_type: BuildingType
    floors: int = Field(ge=1)
    floor_heights_m: list[float]
    plinth_m: float = Field(ge=0)
    eaves_m: float = Field(gt=0)
    roof: Roof
    style: str = ""
    wall_decor: WallDecorKind | None = None  # None — по стилю, NONE — явно без декора
    trim: HouseTrim = HouseTrim()
    materials: list[Material]
    # Акцент обрамления (gf#510, `facade: Акцент обрамления`): цвет ставен и входной двери —
    # 10 % схемы 60-30-10. Нет — прежние правила заливки: материал элемента или цвет класса.
    accent_trim: str | None = Field(default=None, pattern=r"^#[0-9a-f]{6}$")
    door_color: str | None = Field(default=None, pattern=r"^#[0-9a-f]{6}$")
    # Этажей у нижних частей дома (gf#322); нет — правило конвейера «меньшее крыло ниже»
    # (config/plan.toml, [parts]). Остальное — у главной части: floors, eaves_m, roof.
    wing_floors: int | None = Field(default=None, ge=1)
    # Щипец над карнизной стеной со входом назван в тексте (gf#455); шаг 3 ставит его двускатному
    # дому, у остальных признак игнорируется. Условие модели шага 4 его не читает.
    gable_over_entrance: bool = False
    # Дымовые трубы (gf#454, gf#470, gf#471): место каждой на кровле главной части (`ChimneySpot`).
    # Пусто — труб нет; ставит их код, модель шага 4 не видит. Старый вид — число, доля конька,
    # читается как место на коньке.
    chimneys: list[ChimneySpot] = []
    gutters: bool = False  # водосток: желоб по карнизным сторонам и трубы у концов (gf#454)
    # Мансардных окон в плоскости каждого карнизного ската главной части (gf#456, `genfacade/
    # skylights.py`); их ставит код, в условие модели шага 4 поле не входит.
    skylights: int = Field(default=0, ge=0)
    # Слуховые окна главной части (gf#457): ставит код, модель шага 4 их не видит и не ставит —
    # в условие модели (train/tokens.py) поле не входит.
    dormers: list[Dormer] = []
    # Навесы на столбах (gf#472): ставит код по разметке, модель шага 4 и стаб шага 1 — нет;
    # в условие модели поле не входит. Старые файлы без поля — навесов нет.
    porch_roofs: list[PorchRoof] = []

    @field_validator("chimneys", mode="before")
    @classmethod
    def _old_chimneys(cls, value: object) -> object:
        """Доли конька прежних файлов (gf#454) — трубы на коньке."""
        if not isinstance(value, list):
            return value
        return [{"along": v} if isinstance(v, int | float) else v for v in value]

    @model_validator(mode="after")
    def _check(self) -> "HouseSpec":
        if len(self.floor_heights_m) != self.floors:
            n = len(self.floor_heights_m)
            raise ValueError(f"floor_heights_m: высот этажей {n}, а этажей {self.floors}")
        ids = [m.id for m in self.materials]
        if len(ids) != len(set(ids)):
            raise ValueError(f"materials: повторяются id {ids}")
        if self.roof.material is not None and self.roof.material not in ids:
            raise ValueError(f"roof.material: нет в палитре — {self.roof.material}")
        return self

    def floor_levels(self) -> list[float]:
        """Отметки низа каждого этажа и верха последнего: [цоколь, …, верх]."""
        levels = [self.plinth_m]
        for h in self.floor_heights_m:
            levels.append(levels[-1] + h)
        return levels


class Opening(Model):
    kind: OpeningKind
    x_m: float
    width_m: float = Field(gt=0)
    external: bool = True


class ForbiddenZone(Model):
    """Интервал вдоль стороны, где к наружной стене примыкает внутренняя; или, если задана высота
    (`y0_m`–`y1_m`), участок стены под крышей соседней нижней части дома (gf#412): окно в нём
    закрыто кровлей."""

    x0_m: float
    x1_m: float
    y0_m: float | None = None
    y1_m: float | None = None


class Side(Model):
    index: int = Field(ge=0)  # по часовой стрелке от стороны входа
    length_m: float = Field(gt=0)
    orientation: Point  # наружная нормаль, единичный вектор в осях плана (y — вверх)
    openings: list[Opening] = []
    forbidden: list[ForbiddenZone] = []
    has_entrance: bool = False

    @property
    def runs_along_x(self) -> bool:
        """Стена идёт вдоль оси x плана: нормаль смотрит по y."""
        nx, ny = self.orientation
        return abs(ny) > abs(nx)


class Rect(Model):
    """Осевой прямоугольник в плане, метры, y вверх."""

    x0_m: float
    y0_m: float
    x1_m: float
    y1_m: float

    @model_validator(mode="after")
    def _check(self) -> "Rect":
        if self.x1_m - self.x0_m <= EPS or self.y1_m - self.y0_m <= EPS:
            raise ValueError(f"пустой прямоугольник: {self}")
        return self


class PlanOpening(Model):
    """Проём в координатах плана; на стороне ему соответствует `Opening`."""

    kind: OpeningKind
    rect: Rect
    external: bool = True
    sealed: bool = False  # заделан в глухом режиме (`plan-input: Глухой режим заделывает разрывы`)

    @model_validator(mode="after")
    def _check(self) -> "PlanOpening":
        # Глухой режим заделывает наружные разрывы, кроме входа.
        if self.sealed and (self.kind is OpeningKind.ENTRANCE or not self.external):
            raise ValueError(f"заделан может быть только наружный проём, не вход: {self.kind}")
        return self


def signed_area(poly: Polygon) -> float:
    """Площадь со знаком (формула шнурования): меньше нуля — обход по часовой стрелке."""
    pairs = zip(poly, poly[1:] + poly[:1], strict=True)
    return sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in pairs) / 2


class Plan(Model):
    """План этажа во внутреннем формате (спека plan-input); метры, y вверх."""

    walls: list[Rect]
    outline: Polygon
    # Прямоугольные крылья непрямоугольного контура (шаг 2, gf#322); у прямоугольного — пусто:
    # дом из одной части.
    wings: list[Rect] = []
    openings: list[PlanOpening] = []
    sides: list[Side] = []  # заполняет препроцессор
    scale_m_per_px: float = Field(gt=0)
    source: Source

    @model_validator(mode="after")
    def _check_outline(self) -> "Plan":
        if len(self.outline) < 3:
            raise ValueError(f"outline: точек {len(self.outline)}, нужно не меньше трёх")
        if signed_area(self.outline) > -EPS:
            raise ValueError("outline: обход должен быть по часовой стрелке")
        return self


class OpeningVariant(Model):
    kind: VariantKind = VariantKind.REGULAR
    cols: int = Field(default=1, ge=1)  # деление рамы на створки
    rows: int = Field(default=1, ge=1)
    muntin: WindowGrid | None = None  # схема переплёта; None — прежняя сетка cols × rows

    @model_serializer(mode="wrap")
    def _dump(self, handler):
        data = handler(self)
        if data.get("muntin") is None:
            data.pop("muntin", None)
        return data


class Element(Model):
    id: str
    cls: ElementClass
    x_m: float
    y_m: float
    w_m: float = Field(gt=0)
    h_m: float = Field(gt=0)
    floor: int | None = None
    parent: str | None = None  # id окна для подоконника, ставен
    material: str | None = None
    variant: OpeningVariant | None = None
    # Поля, заданные условием, а не моделью: в режиме 2 у проёма из плана — x и ширина
    # (`generation: Режимы отличаются входом`). Один формат на оба режима.
    fixed: list[FixedField] = []

    @model_validator(mode="after")
    def _check_variant(self) -> "Element":
        if self.variant is not None:
            for_door = self.variant.kind in DOOR_KINDS
            if for_door != (self.cls is ElementClass.DOOR):
                raise ValueError(f"элемент {self.id}: вид {self.variant.kind} не для {self.cls}")
        return self


class MaterialZone(Model):
    shape: Polygon
    material: str
    role: ZoneRole

    @classmethod
    def rect(cls, role: ZoneRole, material: str, box: tuple[float, float, float, float]
             ) -> "MaterialZone":
        """Прямоугольная зона x0, y0, x1, y1 — обходом (x0 y0) (x1 y0) (x1 y1) (x0 y1), как у
        синтетики и в ответе модели (`constraints.ZONE_RECT`)."""
        x0, y0, x1, y1 = box
        return cls(role=role, material=material, shape=[(x0, y0), (x1, y0), (x1, y1), (x0, y1)])


class WallRun(Model):
    """Участок стороны в одной части дома (gf#322): x вдоль стены, как у элементов; этажность и
    карниз — свойства части, а не стены, поэтому углы частей сходятся по построению."""

    x0_m: float
    x1_m: float
    part: int = Field(ge=0)  # номер крыла в Plan.wings
    floors: int = Field(ge=1)
    eaves_m: float = Field(gt=0)


class SideFacade(Model):
    side: Side
    elements: list[Element] = []
    zones: list[MaterialZone] = []
    # Не генерируется: прямоугольник стены считает развёртка (unfold.py) из HouseSpec и стороны.
    silhouette: Polygon | None = None
    # Участки по частям дома, слева направо; пусто — вся стена одной части, как в HouseSpec.
    runs: list[WallRun] = []

    @model_validator(mode="after")
    def _check_parents(self) -> "SideFacade":
        ids = [e.id for e in self.elements]
        if len(ids) != len(set(ids)):
            raise ValueError(f"сторона {self.side.index}: повторяются id элементов")
        for e in self.elements:
            if e.parent is not None and e.parent not in ids:
                raise ValueError(f"элемент {e.id}: нет родителя {e.parent}")
        return self


class WallGable(Model):
    """Щипец над карнизной стеной (gf#431, `facade: Щипец над карнизной стеной`): над участком
    [x0, x1] стороны `side` (x — как у элементов) — треугольник от карниза части с уклоном
    pitch_deg; его кровля идёт от стены над скатом дома до конька."""

    side: int = Field(ge=0)
    x0_m: float = Field(ge=0)
    x1_m: float
    pitch_deg: float = Field(gt=0, lt=90)

    @model_validator(mode="after")
    def _check_span(self) -> "WallGable":
        if self.x1_m <= self.x0_m + EPS:
            raise ValueError(f"щипец на стороне {self.side}: x {self.x0_m}–{self.x1_m}")
        return self


class FacadeSheet(Model):
    """Результат запроса: параметры дома и фасады всех сторон."""

    spec: HouseSpec
    facades: list[SideFacade]
    # Крылья контура, на которых стоят части дома (gf#322): прямоугольники в координатах углов
    # листа (`unfold.plan_corners`), номер — `WallRun.part`. Пусто — дом без частей. Номера хранит
    # лист, а не пересчитывает разбиение контура: оно менялось, а лист остаётся тем, каким собран.
    wings: list[Rect] = []
    # Крыша каждого крыла (gf#431, `facade: Крыша над частями дома`), номер — как у `wings`.
    # Пусто — над всеми частями крыша дома (`spec.roof`).
    roofs: list[Roof] = []
    # Щипцы над карнизными стенами (gf#431): пока только из разметки настоящих домов.
    wall_gables: list[WallGable] = []

    @model_validator(mode="after")
    def _check_parts(self) -> "FacadeSheet":
        if self.roofs and len(self.roofs) != len(self.wings):
            raise ValueError(f"крыш частей {len(self.roofs)}, а крыльев {len(self.wings)}")
        if any(r.material != self.spec.roof.material for r in self.roofs):
            raise ValueError("покрытие крыши части — не покрытие дома: оно одно на дом")
        for f in self.facades:
            for r in f.runs:
                if self.wings and r.part >= len(self.wings):
                    raise ValueError(f"сторона {f.side.index}: участок части {r.part}, "
                                     f"а крыльев {len(self.wings)}")
        for g in self.wall_gables:
            if g.side >= len(self.facades) or g.x1_m > self.facades[g.side].side.length_m + EPS:
                raise ValueError(f"щипец на стороне {g.side} x {g.x0_m}–{g.x1_m} — не на стене")
        return self

    @model_validator(mode="after")
    def _check_materials(self) -> "FacadeSheet":
        palette = {m.id for m in self.spec.materials}
        for f in self.facades:
            used = [e.material for e in f.elements if e.material] + [z.material for z in f.zones]
            missing = sorted(set(used) - palette)
            if missing:
                raise ValueError(f"сторона {f.side.index}: материалов нет в палитре — {missing}")
        return self


class Description(Model):
    kind: TextKind
    text: str


class Sample(Model):
    """Обучающий или тестовый пример: дом с эталонными фасадами (спека data, «Пример»)."""

    # id — имя файла примера: без «/» и «..», не с «_» (так начинается опись источника).
    id: str = Field(pattern=r"^[A-Za-z0-9][\w.-]*$")
    source: Source
    split: Split
    plan: Plan | None = None  # нет у источников без плана (CMP)
    sheet: FacadeSheet
    texts: list[Description] = []

    @model_validator(mode="after")
    def _check_sides(self) -> "Sample":
        if self.plan is not None and len(self.plan.sides) != len(self.sheet.facades):
            raise ValueError(f"сторон плана {len(self.plan.sides)}, "
                             f"а фасадов {len(self.sheet.facades)}")
        return self


class Violation(Model):
    """Нарушение, найденное валидатором (спека evaluation, «Нарушение»)."""

    rule: Rule
    severity: Severity
    side: int | None = None
    element: str | None = None
    message: str
