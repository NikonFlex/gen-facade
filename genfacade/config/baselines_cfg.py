from pathlib import Path
from typing import Self

from pydantic import Field, model_validator

from genfacade.config.base import Section
from genfacade.schema import (
    ElementClass,
    LlmProvider,
    Mode,
)


class GenPlanRule(Section):
    window: tuple[float, float]


class EvoVecRun(Section):
    code: Path         # папка EvoVec-Evolutionary-Image-Vectorization клона VGLib
    generations: int   # STEP_EVOL EvoVec
    individuals: int   # INDIVIDUAL_COUNT EvoVec


class VtracerRun(Section):
    """Параметры `vtracer.convert_image_to_svg_py` — как в библиотеке (имена те же)."""

    colormode: str
    hierarchical: str
    mode: str
    filter_speckle: int
    color_precision: int
    layer_difference: int
    corner_threshold: int
    length_threshold: float
    max_iterations: int
    splice_threshold: int
    path_precision: int


class Texture(Section):
    """Загрязнение растра: полоски обшивки и шум, чтобы растр не был идеально плоским."""

    siding_px: int      # линия обшивки на стене каждые столько строк; 0 — без линий
    siding_dim: float   # на сколько линия темнее стены, доля яркости
    noise: float        # стандартное отклонение шума по каналу, 0–255; 0 — без шума


class Vectorizer(Section):
    """Базовый подход «растр + готовый векторизатор» (config/baselines.toml, gf#17)."""

    python: Path       # интерпретатор venv со сторонними библиотеками
    worker: Path       # tools/vectorize_worker.py
    jobs: int          # процессов векторизатора разом
    long_side_px: int  # длинная сторона растра стены
    min_side_px: float  # область с меньшей стороной — крошка трассировки, не элемент
    match_iou: float   # IoU, с которого элемент векторизатора — тот же элемент эталона (damage.py)
    align_px: float    # допуск «на одной линии», пикселей растра: шаг растра ≈ 2 см
    min_visible: float  # элемент эталона, у которого на растре виден меньший цвет класса, спрятан
    hidden_path_share: float  # путь SVG, чей цвет виден на меньшей доле его рамки, закрыт
    open_radius_px: int  # полоски класса тоньше 2·этого + 1 пикселей — сглаживание края, не элемент
    texture: Texture
    evovec: EvoVecRun
    vtracer: VtracerRun
    colors: dict[ElementClass, str]  # цвет класса на растре: разведены, чтобы квантование не слило

    @model_validator(mode="after")
    def _every_class_has_color(self) -> "Vectorizer":
        if missing := set(ElementClass) - set(self.colors):
            raise ValueError(f"vectorizer.colors: нет цвета у классов {sorted(missing)}")
        return self


class LlmEndpoint(Section):
    """Один поставщик LLM: модель, переменная окружения с ключом и цена, доллары за 1 млн
    токенов. Ключ берётся из окружения по имени `key_env`, не из файла."""

    model: str
    key_env: str | None = None  # у заглушки ключа нет
    base_url: str | None = None  # OpenAI-совместимый API другого поставщика (DeepSeek)
    usd_per_mtok_in: float = Field(ge=0)
    usd_per_mtok_out: float = Field(ge=0)


class LlmPrompt(Section):
    """Слова промпта; `{…}` подставляет genfacade/llm.py."""

    instruction: str     # как читать запись и что отвечать; {grid_m} — шаг сетки
    vocabulary: str      # подпись списка служебных токенов; {words}
    example: str         # подпись примера; {n}
    house: str           # описание дома словами; {type} {floors} {roof} {style} {sides}
    mode: dict[Mode, str]  # условие режима словами
    condition: str       # подпись условия
    answer: str          # подпись ответа


class Llm(Section):
    """LLM без дообучения (gf#162): few-shot из синтетики, запись токенами, тот же разбор,
    привязка и валидатор, что у модели."""

    shots: int = Field(ge=0)       # примеров в промпте
    pool: int = Field(ge=1)        # домов синтетики train, из которых берутся ближайшие
    seed: int                      # какие дома пула и как досэмплировать
    attempts: int = Field(ge=1)    # попыток на дом, как `[layout] attempts` у модели
    temperature: float             # как у LayoutGPT и LayoutPrompter
    max_output_tokens: int = Field(ge=1)
    timeout_s: float = Field(gt=0)  # ожидание ответа поставщика: дольше — отказ, не зависание
    chars_per_token: float = Field(gt=0)  # оценка токенов для --dry-run: знаков на токен
    providers: dict[LlmProvider, LlmEndpoint]
    prompt: LlmPrompt

    @model_validator(mode="after")
    def _every_provider(self) -> Self:
        if missing := set(LlmProvider) - set(self.providers):
            raise ValueError(f"llm.providers: нет поставщиков {sorted(missing)}")
        return self


class GeneratorSize(Section):
    """Размер картинки генератора по пропорции стены."""

    long_side_px: int   # длинная сторона
    step_px: int        # стороны кратны (VAE и UNet: 8, SDXL — 64)
    min_side_px: int    # короткая сторона не меньше: узкая стена не превращается в щель


class GeneratorPrompt(Section):
    """Промпт генератора: описание дома из параметров шага 1 + одна и та же приписка про чертёж."""

    house: str          # шаблон: {floors}, {building}, {walls}, {roof}
    drawing: str        # приписка: фасад-чертёж, а не фото
    negative: str
    colors: dict[str, str]  # имя цвета → #rrggbb; цвет материала называется ближайшим


class Diffusion(Section):
    """Общие поля запуска диффузионной модели."""

    model: str          # репозиторий HuggingFace
    subfolder: str = ""  # папка весов в репозитории; пусто — корень
    steps: int
    guidance: float
    long_side_px: int   # размер картинки модели: у SDXL 1024, у SD 1.5 512 (обучены на них)


class SdxlRun(Diffusion):
    """А. Глухой режим: SDXL по тексту."""


class CnetRun(Diffusion):
    """Б. Окна из плана: ControlNet по маске эталонной стены (окна и двери плана)."""

    conditioning_scale: float
    background: str     # цвет стены на маске: обучали на масках Facades
    facade: str
    window: str
    door: str


class GeneratorDetect(Section):
    """Рамки на картинке стены: OWLv2 (tools/owl_boxes.py) и отсев по доле стены."""

    through_vtracer: bool  # искать на отрисовке SVG vtracer, а не на картинке генератора
    min_w: float
    max_w: float
    min_h: float
    max_h: float


class Generator(Section):
    """Базовый подход «растр от генератора + векторизатор» (config/baselines.toml, gf#17)."""

    seed: int
    size: GeneratorSize
    prompt: GeneratorPrompt
    sdxl: SdxlRun
    cnet: CnetRun
    detect: GeneratorDetect


class Baselines(Section):
    """Базовые подходы (config/baselines.toml, `evaluation: Базовые подходы`)."""

    genplan: GenPlanRule
    vectorizer: Vectorizer
    generator: Generator
    llm: Llm
