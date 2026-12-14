from enum import StrEnum
from pathlib import Path
from typing import Self

from pydantic import Field, model_validator

from genfacade.config.base import Section
from genfacade.schema import (
    CheckState,
    ContourKind,
    DataAttr,
    DataRole,
    ElementClass,
    LevelKind,
    MarkKind,
    MarkShape,
    Mode,
    PaletteRole,
    PlanShape,
    PorchKind,
    RejectReason,
    RoofKind,
    RuleDraw,
    RuleFrom,
    RuleVariant,
    RunOutcome,
    Source,
    Trim,
    VariantKind,
    WallDecorKind,
    WindowGrid,
    ZoneRole,
)


class Server(Section):
    host: str
    port: int


class ViewerPaths(Section):
    runs_dir: Path
    plans_dirs: list[Path]


class ModeLabel(Section):
    title: str
    hint: str


class Tone(StrEnum):
    """Окраска состояния на странице: класс темы смотрелки (viewer/static/theme.css, .status)."""

    OK = "ok"
    BAD = "bad"
    WARN = "warn"
    MUTED = "muted"


class OutcomeLabel(Section):
    """Итог прогона на странице «Дома» (gf#356): подпись и окраска."""

    title: str
    tone: Tone


class Labels(Section):
    """Подписи смотрелки к значениям enum из schema.py: страница берёт их отсюда."""

    mode: dict[Mode, ModeLabel]
    cls: dict[ElementClass, str]
    role: dict[ZoneRole, str]
    variant: dict[VariantKind, str]
    roof: dict[RoofKind, str]
    outcome: dict[RunOutcome, OutcomeLabel]
    style: dict[str, str]           # стиль стаба шага 1 (models.toml, style_words) — «Новый дом»
    trim: dict[Trim, str]           # выводимый элемент — «Новый дом»
    shape: dict[ContourKind, str]   # вид контура случайного плана — «Новый дом»
    kind: dict[str, str]            # вид материала стен, который можно назвать в тексте
    color: dict[str, str]           # цвет, который можно назвать в тексте: слово → русское
    # Выбор в панели «Переодеть дом» (gf#527): схемы переплёта и виды элементов дома.
    window_grid: dict[WindowGrid, str] = {}
    sill: dict[str, str] = {}
    canopy: dict[str, str] = {}
    wall_decor: dict[WallDecorKind, str] = {}
    door: dict[str, str] = {}
    shutters: dict[str, str] = {}
    casing: dict[str, str] = {}
    none: str                       # выбор «элемента нет» у ставен и наличников


class SamplesView(Section):
    shown: int


class RuleItem(Section):
    """Правило на странице «Правила» (gf#356): число берётся из конфига, а не пишется сюда."""

    id: str
    title: str
    text: str                       # что утверждает правило и кто его держит
    number_from: RuleFrom
    key: str                        # поле Checks или параметр правила свода
    guideline: str | None = None    # правило свода: его параметр, источники и цитаты
    unit: str = "м"
    holds: str                      # где держится: привязка (шаг 5), валидатор, страж синтетики
    draw: RuleDraw
    good: float                     # на картинке «так» значение = число × good
    bad: float                      # на картинке «не так» значение = число × bad


class RuleSheet(Section):
    """Стена, на которой рисуются картинки правил: размеры — одни на все правила."""

    wall_m: float
    depth_m: float
    window_m: tuple[float, float]
    door_m: tuple[float, float]
    sill_m: float


class Rules(Section):
    sheet: RuleSheet
    captions: dict[RuleVariant, str]   # подпись под картинкой «так» и «не так»
    item: list[RuleItem]


class DataSetLabel(Section):
    """Набор данных на странице «Данные»: чем он служит и в каком порядке."""

    title: str
    role: DataRole
    note: str       # что это
    origin: str     # откуда и на каких условиях
    how: str        # как участвует в обучении и что генерирует
    modes: str      # какие режимы шага 4 из него получаются


class DataView(Section):
    """Страница «Данные» (gf#356): сколько домов корпуса читать для долей, сколько примеров
    показывать, подписи наборов и признаков."""

    stats_sample: int = Field(gt=0)
    examples: int = Field(gt=0)
    page_size: int = Field(gt=0)
    sheet_cache: int = Field(gt=0)
    roles: dict[DataRole, str]
    shapes: dict[PlanShape, str]
    sets: dict[Source, DataSetLabel]
    attrs: dict[DataAttr, str]


class Review(Section):
    """Слепая проверка листов глазами (gf#268, viewer/review.py): какие строки реального теста
    показывать на доме, от чего перемешивать их места, по каким режимам идти и показывать ли
    настоящий дом отдельно."""

    rows: list[str]
    seed: int
    modes: list[Mode]
    reference: bool


Size = tuple[float, float]


class MarkupColors(Section):
    """Цвета рамок на странице правки (gf#348); те же берёт `tools/markup.py overlay` — картинка
    сверки и страница не расходятся. Имена CSS: их понимают и браузер, и Pillow."""

    cls: dict[ElementClass, str]   # рамка элемента по классу
    levels: str                    # земля, чистый пол, этажи, края стены
    zone: str                      # вторая отделка
    outline: str                   # силуэт стены выше карниза
    roof: str
    selected: str                  # выбранная рамка


class MarkupLabels(Section):
    state: dict[CheckState, str]
    reason: dict[RejectReason, str]
    level: dict[LevelKind, str]
    house: dict[str, str]          # поле дома на панели правки (gf#470): поле или trim.<элемент>
    mark_kind: str                 # подпись списка видов у выбранной отметки
    build_sheet: str               # заголовок листа, собранного модулем из разметки (gf#470)
    build_house: str               # заголовок 3D дома из разметки
    build_plan: str                # заголовок плана, собранного сборщиком разметки
    build_source_plan: str         # подпись исходного плана листа рядом с ним
    build_wait: str                # пока дом собирается
    mark_depth: str                # подпись поля выноса отметки от стены вида (gf#471)
    variant_kind: str              # подписи полей вида проёма у выбранного окна, двери (gf#471)
    variant_cols: str
    variant_rows: str
    no_variant: str                # «вида нет» — вариант проёма не записан
    empty_kind: str                # «вид не записан» в списках видов
    delete_mark: str
    delete_zone: str
    no_color: str                  # у роли палитры цвет не задан (gf#470)
    role: dict[PaletteRole, str]   # подпись цвета роли палитры


class MarkStyle(Section):
    """Отметка на виде (gf#470): подпись кнопки, как ставится, цвет и поля новой отметки."""

    label: str
    shape: MarkShape
    color: str
    size_m: Size | None = None     # от касания: ширина × высота, м; у касания-точки нет
    defaults: dict[str, str | int | float] = {}   # поля новой отметки, кроме места на виде
    depth: bool = False            # есть вынос от стены вида, м (gf#471)


class ZoneStyle(Section):
    """Зона второй отделки на виде (gf#470): подпись кнопки и размер от касания, м."""

    label: str
    size_m: Size


class MarkupEditor(Section):
    """Страница правки разметки (/markup, gf#348, viewer/markup.py): откуда очередь домов, куда
    пишется правка, как жмутся листы и какого размера рамка от касания."""

    folder: Path                   # <дом>.toml очереди; правка пишется туда же (папка разметки)
    source: str                    # ключ `data.manual.paths.pdf_dirs`: где листы домов
    state_file: str                # состояние очереди — в папке разметки
    original_dir: str              # исходная разметка автоматики: подпапка, сборщик её не читает
    cache_dir: Path                # сжатые листы
    image_max_side: int            # длинная сторона листа и плана для страницы, px
    image_quality: int = Field(ge=1, le=95)  # качество JPEG сжатого листа и плана
    build_px_per_m: int = Field(gt=0)  # текстуры стен 3D панели сборки: пересобирается на правку
    build_pixel_ratio: float = Field(gt=0)  # потолок плотности пикселей холста 3D панели сборки
    add_classes: list[ElementClass]  # что можно добавить кнопкой; размер — в default_size_m
    default_size_m: dict[ElementClass, Size]  # рамка от касания: ширина и высота, м
    min_box_m: float               # рамка меньше этого при отпускании — касание, не рамка
    roof_items: bool               # трубы и водостоки на странице: нет — скрыты и не строятся
    porch_kind_labels: dict[PorchKind, str]  # подписи видов кровли навеса в выборе отметки (gf#472)
    mark_depth_step_m: float       # шаг поля выноса отметки от стены вида (труба, крыльцо; gf#471)
    view_pad_m: float              # поле вокруг рисунка фасада в окне вида стороны, м вида (gf#470)
    ink_level: int                 # серость пикселя листа (0–255), темнее — рисунок, а не бумага
    build_delay_ms: int            # пауза после правки перед пересборкой листа и 3D, мс
    plan_image: str                # исходная страница плана в папке листа дома (gf#470)
    build_height_px: int           # высота панели «лист модуля и 3D» на странице, px (gf#470)
    house_step: dict[str, float]   # шаг числовых полей дома на панели правки (gf#470)
    marks: dict[MarkKind, MarkStyle]
    zone: ZoneStyle
    colors: MarkupColors
    labels: MarkupLabels

    @model_validator(mode="after")
    def _complete(self) -> Self:
        """Подпись и цвет есть у каждого значения enum, размер — у каждого добавляемого класса."""
        need = {
            "цвет класса": (set(self.colors.cls), set(ElementClass)),
            "подпись состояния": (set(self.labels.state), set(CheckState)),
            "подпись причины": (set(self.labels.reason), set(RejectReason)),
            "подпись линии": (set(self.labels.level), set(LevelKind)),
            "подпись роли": (set(self.labels.role), set(PaletteRole)),
            "размер рамки": (set(self.default_size_m), set(self.add_classes)),
            "отметка": (set(self.marks), set(MarkKind)),
        }
        for what, (have, want) in need.items():
            if have != want:
                raise ValueError(f"{what}: не хватает или лишнее {sorted(have ^ want)}")
        return self


class CatalogSample(Section):
    """Образец, на котором каталог рисует вид (gf#354): дом и стена того же размера для каждого
    вида, чтобы картинки сравнивались. Дом — параметры стаба шага 1 (models/stub_data), здесь
    только размеры; окно и дверь — по виду, остальное — как у листа."""

    width_m: float                # дом: длинная сторона
    depth_m: float                # дом: короткая сторона, на ней фронтон и вход
    wall_m: float                 # отдельная стена для окон, дверей и выводимых элементов
    sill_m: float                 # низ окна над землёй
    window_at: float              # окно и дверь рядом на одной стене (отделки): где стоит окно,
    door_at: float                # где дверь — доля свободной длины стены, 0 — слева, 1 — справа
    door_m: Size
    window_m: dict[str, Size]     # вид окна → ширина × высота; `default` — вида нет в таблице


class CatalogSection(Section):
    """Раздел каталога: заголовок и пояснение для страницы, а откуда брать источник вида в
    docs/library-catalog.md — подзаголовки (по куску текста) и строка таблицы (по куску первой
    ячейки, если в таблице вперемешку подоконники и наличники)."""

    title: str
    note: str = ""
    doc_headings: list[str] = []
    doc_row: str = ""


class Catalog(Section):
    """Вкладка «Каталог» смотрелки (/catalog, gf#354): состав — из конфига, порядок и тексты
    разделов — отсюда. Идентификатор раздела — имя построителя в viewer/catalog.py."""

    doc: Path                     # источник видов; нет файла — источников нет
    sample: CatalogSample
    labels: dict[str, str]        # подписи к строкам «Что у вида» и группам
    sections: dict[str, CatalogSection]


class Viewer(Section):
    server: Server
    paths: ViewerPaths
    samples: SamplesView
    review: Review
    markup: MarkupEditor
    catalog: Catalog
    data_view: DataView
    rules: Rules
