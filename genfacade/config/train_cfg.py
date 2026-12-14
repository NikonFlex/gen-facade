from pathlib import Path
from typing import Self

from pydantic import Field, model_validator

from genfacade.config.base import Section
from genfacade.schema import (
    Device,
    ElementClass,
    HouseScore,
    Source,
    Split,
)


class Tokens(Section):
    """Запись дома токенами (config/tokens.toml)."""

    grid_m: float
    max_m: float


class GPTSize(Section):
    block: int
    layers: int
    heads: int
    width: int
    dropout: float


class Fit(Section):
    epochs: int
    batch: int
    lr: float
    min_lr: float
    warmup_steps: int
    weight_decay: float
    betas: tuple[float, float]
    grad_clip: float
    seed: int
    device: Device
    bf16: bool
    compile: bool
    save_every: int
    init: Path | None = None        # дообучение: веса с этого чекпойнта (gf#198)
    mix: dict[Source, int] = {}     # источник → сколько его последовательностей train подмешать
    skip_longer: bool = False       # длиннее окна модели — не учить (окно чекпойнта не растёт)


class Sampling(Section):
    """Как модель выбирает следующий токен: температура и top-k (0 — весь словарь)."""

    temperature: float
    top_k: int


class SampleRun(Sampling):
    count: int
    batch: int


class Evaluate(Section):
    count: int
    batch: int
    untrained: int


class Probe(Section):
    every: int
    count: int


class TrainPaths(Section):
    runs_dir: Path


class Train(Section):
    """Обучение модели шага 4 (config/train.toml, gf#106)."""

    model: GPTSize
    fit: Fit
    sample: SampleRun
    eval: Evaluate
    probe: Probe
    paths: TrainPaths


class RealismReference(Section):
    """С какими домами сравнивается правдоподобие ответа в «лучшем из N» (gf#213)."""

    source: Source
    split: Split


class Svd(Section):
    px_per_m: float
    k_max: int


class Calibrate(Section):
    reference: int


class Visual(Section):
    px_per_m: float
    canvas_m: tuple[float, float]
    batch: int
    device: Device
    kid_subset: int
    kid_subsets: int
    background: str
    colors: dict[ElementClass, str]  # опечатка в классе элемента — ошибка загрузки


class Realism(Section):
    k: int
    subsets: int
    house_score: HouseScore  # по какой оценке дома «лучший из N» выбирает ответ
    marginal_window: float   # окно marginal: ± столько разбросов признака
    features: list[str]  # имена из metrics/wall_features.FEATURES; опечатка — ошибка при счёте
    size_tol_m: float
    axis_tol_m: float
    zone_step_m: float


class Realtest(Section):
    bootstrap: int = Field(ge=1)
    summary: list[str]   # колонки таблицы метрик (metrics/table.py, COLUMNS) в summary.md
    stability: list[str]  # колонки сводки по вариантам сэмплинга (metrics/stability.py)
    digits: int          # знаков после запятой в сводке по вариантам
    slices: dict[str, str]  # срез домов (gf#328): имя → источник разметки; строки `<строка>@<имя>`


class Tolerances(Section):
    """Датчик допусков tools/tolerance_probe.py (gf#403)."""

    percentiles: list[float]  # процентили распределений: допуск берётся по одному из них
    pick: float               # процентиль, предлагаемый как допуск (столбец «предварительно»)


class BlindDensity(Section):
    """Полосы длины стены датчика плотности окон (gf#270, genfacade/metrics/blind_density.py):
    короткая — короче short_max_m, средняя — до medium_max_m, длинная — от medium_max_m."""

    short_max_m: float
    medium_max_m: float

    @model_validator(mode="after")
    def _bands_ordered(self) -> Self:
        if not 0 < self.short_max_m < self.medium_max_m:
            raise ValueError(f"blind_density: нужны 0 < short_max_m < medium_max_m, "
                             f"а не {self.short_max_m} и {self.medium_max_m}")
        return self


class HumanStudy(Section):
    """Опыт с оценками людей (gf#389, metrics/human_study.py): дома и пары на оценщика, контроль
    внимания, повторы для самосогласованности и итерации бутстрэпа доверительных интервалов."""

    houses: int
    pairs_per_rater: int
    attention_pairs: int
    repeat_pairs: int
    attention_min: float
    bootstrap: int
    seed: int


class Metrics(Section):
    """Метрики оценки (config/metrics.toml, gf#16, gf#143, gf#210)."""

    seed: int
    pairs: int
    quantile_points: int
    svd: Svd
    blind_density: BlindDensity
    realism: Realism
    calibrate: Calibrate
    visual: Visual
    realtest: Realtest
    human_study: HumanStudy
    tolerances: Tolerances
