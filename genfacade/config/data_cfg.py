from pathlib import Path

from pydantic import Field

from genfacade.config.base import Section
from genfacade.obj import Label
from genfacade.schema import (
    ElementClass,
    HouseTrim,
    Split,
)


class DataPaths(Section):
    samples_dir: Path
    stroim_dir: Path | None = None
    resplan_dir: Path | None = None


class BuildingNetPaths(Section):
    models_dir: Path
    component_labels: Path
    splits: dict[Split, Path]  # часть официального разбиения → список моделей


class BuildingNet(Section):
    """Извлечение коттеджей BuildingNet (config/data.toml, `data: Извлечение BuildingNet`)."""

    paths: BuildingNetPaths
    categories: list[str]
    door_height_m: float
    door_quantile: float
    facing_m: float
    profile_step_m: float
    min_wall_m: float
    min_coverage: float
    min_side_m: float
    min_jog_m: float
    max_sides: int
    floor_height_m: float
    max_plinth_m: float
    min_element_m: float
    inside_share: float
    wall_m: float
    material: str
    classes: dict[Label, ElementClass]  # опечатка в метке или классе — ошибка загрузки


class ManualPaths(Section):
    markup_dir: Path               # <источник>/<дом>.toml
    pdf_dirs: dict[str, Path]      # источник (папка разметки) → где его листы PDF


class MarkupCompare(Section):
    """Допуски сверки разметки с эталоном (`tools/markup_compare.py`, gf#470)."""

    tol_pitch_deg: float
    tol_overhang_m: float  # и карнизный, и фронтонный свес
    tol_plinth_m: float
    tol_floor_m: float     # высота каждого этажа
    iou_min: float         # рамка окна или двери найдена, если пересечение с эталонной не меньше


class MarkupColors(Section):
    """Снятие цветов отделки с листа (`tools/markup_colors.py`, gf#470)."""

    min_pixels: int   # у роли пикселей меньше — цвет не пишется: мест роли нет или они узкие
    line_dark: int    # пиксели темнее (средняя яркость 0–255) — линии чертежа, в медиану не идут
    paper_min: int    # медиана, у которой все каналы не ниже, — бумага чертежа, а не цвет отделки


class ManualSplits(Section):
    """Разбиение источников ручной разметки на train / val / test для дообучения (gf#390)."""

    train_sources: list[str]
    val_share: float = Field(ge=0, lt=1)
    test_share: float = Field(ge=0, lt=1)
    seed: int
    manifest: Path  # неизменяемый манифест: ID дома → часть и SHA-256 TOML (gf#733)


class Manual(Section):
    """Ручная разметка реальных коттеджей (config/data.toml, `data: Реальные коттеджи — тест`)."""

    paths: ManualPaths
    length_tol_m: float
    chimney_beyond_m: float
    chimney_across_digits: int  # отступ трубы от конька округляется до стольких знаков, м (gf#471)
    eaves_tol_m: float
    wall_m: float
    inside_share: float
    link_tol_m: float
    pillar_slack_m: float  # `pillar` дальше этого за краем отрезка навеса — не его (gf#472)
    gable_tol_m: float  # окно во фронтоне за стеной с фронтоном модуля не дальше этого (gf#321)
    trim: HouseTrim
    compare: MarkupCompare
    colors: MarkupColors
    splits: ManualSplits


class Data(Section):
    """Данные для обучения и теста (config/data.toml, спека data)."""

    paths: DataPaths
    buildingnet: BuildingNet
    manual: Manual
