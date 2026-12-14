from pydantic import Field

from genfacade.config.base import Section
from genfacade.schema import (
    ElementClass,
    GuidelineCheck,
    GuidelineUse,
    Region,
)


class Gaps(Section):
    min_opening_px: float
    min_band_overlap: float


class Outline(Section):
    jog_px: float
    stray_area: float


class Parts(Section):
    """Какие крылья дома ниже главного (gf#322, `facade: Части дома`)."""

    ratio: float       # крыло меньше этой доли площади главного — кандидат в нижнее
    wing_min_m: float  # уже этого (меньшая сторона) — выступ, а не крыло: на высоте главной части
    drop_floors: int   # на сколько этажей нижнее крыло ниже главной части, если текст молчит
    annex_shed: bool   # при генерации у пристройки односкатная крыша (gf#431); нет — крыша дома
    annex_pitch_deg: float  # её уклон
    entrance_gable_share: float    # щипец над входом по слову текста: доля участка стены (gf#455)
    entrance_gable_pitch_deg: float  # его уклон
    entrance_gable_min_m: float    # уже этого щипец не строится


class PlanConfig(Section):
    gaps: Gaps
    outline: Outline
    parts: Parts


GuidelineParams = dict[str, ElementClass | float | list[float]]


def param_number(params: GuidelineParams, key: str, default: float | None = None) -> float:
    """Число параметра правила свода: значение из guidelines.toml, проверенное по виду.

    Ключа нет — default (если задан); иначе отказ: опечатку в имени ловит тест `PARAMS`, а сюда
    значение обязано прийти числом (`Config.load` проверяет состав ключей, а не их вид)."""
    value = params[key] if key in params else default
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"guidelines: параметр {key} — не число: {value!r}")
    return float(value)


def param_numbers(params: GuidelineParams, key: str,
                  default: list[float] | None = None) -> list[float]:
    """Ряд чисел параметра правила: ширины, высоты (в метрах)."""
    value = params[key] if key in params else default
    if not isinstance(value, list) or any(isinstance(v, bool) or not isinstance(v, (int, float))
                                          for v in value):
        raise ValueError(f"guidelines: параметр {key} — не ряд чисел: {value!r}")
    return [float(v) for v in value]


def param_class(params: GuidelineParams, key: str) -> ElementClass:
    """Класс элемента параметра правила (`cls`): окно, дверь, ставня."""
    value = params[key]
    if not isinstance(value, ElementClass):
        raise ValueError(f"guidelines: параметр {key} — не класс элемента: {value!r}")
    return value


class Checks(Section):
    """Шаг 5: допуски привязки и валидатора (config/checks.toml); norms — параметры правил свода
    с `use = ["validate"]` по виду проверки (gf#242): их не пишут в checks.toml, их кладёт `load`
    из guidelines.toml — число нормы в одном месте."""

    eps_m: float
    align_m: float
    snap_m: float
    window_jump_m: float
    porch_min_m: float
    porch_pad_m: float
    door_spread_m: float
    door_min_w_m: float
    corner_min_m: float
    slope_offset_m: float  # окно во фронтоне — не ближе к скату (gf#321)
    attic_knee_m: float    # окно под скатом — низом не ниже карниза на столько (gf#321)
    slope_share: float = Field(gt=0, le=1)  # доля рамки окна `slope` в стене (gf#319)
    pane_min_w_m: float = Field(gt=0)  # ячейка стекла окна не уже (gf#413)
    pane_min_h_m: float = Field(gt=0)  # ... и не ниже
    norms: dict[GuidelineCheck, GuidelineParams] = {}


class GuidelineSource(Section):
    doc: str      # документ и год
    file: str     # текст источника, путь от tmp/facade-rules/ (вне git)
    where: str    # страница или пункт
    quote: str    # дословно, на языке источника
    checked: bool  # цитата найдена в тексте источника


class Guideline(Section):
    """Правило фасада из свода (gf#209): что утверждает, чем проверяется, откуда взято."""

    id: str
    text: str
    check: GuidelineCheck
    params: GuidelineParams = {}
    applies: list[Region]
    use: list[GuidelineUse] = []
    note: str = ""
    source: list[GuidelineSource]


class Guidelines(Section):
    """Свод правил фасада (config/guidelines.toml): нормы, pattern books, руководства, книги."""

    guideline: list[Guideline]
