from genfacade.config.base import Section
from genfacade.schema import (
    ContourKind,
    PaletteRole,
    Placement,
    RoofKind,
    VariantKind,
)

Range = tuple[float, float]


class Canvas(Section):
    px_per_m: int
    margin_m: float


class HouseSize(Section):
    grid_m: float
    wall_m: float


class OpeningRules(Section):
    placement: Placement
    grid_m: float
    corner_clear_m: float
    # окно — не ближе к углу стены: правило свода window_corner_distance, когда оно в страже
    # (gf#213); в файле настроек его нет — ставит datasets/synthetic/build.rules (gf#212)
    window_corner_m: float = 0.0
    between_m: float
    widths_per_house: int
    per_bay_weights: list[float]
    entrance_long_p: float
    blind_long_p: float
    blind_short_p: float
    upper_on_axes_p: float


class Partitions(Section):
    room_m: float
    min_room_m: float
    passage_m: float


class Contours(Section):
    """Непрямоугольные контуры (config/synthetic.toml, [contours], `data: Ступени данных`)."""

    weights: dict[ContourKind, float]  # вид контура → вес; доля непрямоугольных — всё, кроме rect
    wing_min_m: float                  # крыло (прямоугольная часть дома) не уже
    arm_min_m: float                   # уступ у пристройки, ножки и эркера — от угла не меньше
    stem_depth_m: Range                # ножка T
    annex_width_m: Range
    annex_depth_m: Range
    bay_width_m: Range
    bay_depth_m: Range                 # эркер глубже 0,6 м — часть контура (gf#199)


class Composite(Section):
    """Составные крыши синтетики (config/synthetic.toml, [spec.composite], gf#431)."""

    part_p: float                  # доля скатных домов с крыльями, у которых у пристроек своя крыша
    part_pitch_deg: list[float]    # уклон односкатной крыши пристройки
    wall_gable_p: float            # доля двускатных домов со щипцом над входом
    wall_gable_share: Range        # ширина щипца — доля длины участка стены
    wall_gable_min_m: float        # щипец уже не строится
    wall_gable_pitch_deg: list[float]


class SpecRules(Section):
    floors_weights: list[float]
    grid_m: float
    styles: list[str]
    palette: dict[PaletteRole, list[str]]  # виды — из library.toml
    roof_weights: dict[RoofKind, float]    # вид крыши дома → вес (gf#320)
    composite: Composite


class Windows(Section):
    head_m: Range
    lintel_m: float
    heights_m: list[float]
    sill_m: Range
    narrow_max_w_m: float
    narrow_heights_m: list[float]
    wide_min_w_m: float
    wide_floor_p: float
    sash_max_w_m: float
    transom_min_h_m: float


class Door(Section):
    height_m: float
    transom_m: float
    weights: dict[str, float]
    glazed_panes: tuple[int, int]


class Cornice(Section):
    height_m: float
    min_m: float


class TrimWeights(Section):
    """Веса видов выводимых элементов дома (config/synthetic.toml, [facade.trim])."""

    sill: dict[str, float]
    casing: dict[str, float]
    shutters: dict[str, float]
    canopy: dict[str, float]
    door: dict[str, float]


class FinishRules(Section):
    """Зоны отделки синтетики (config/synthetic.toml, [facade.finish]): не путать с отделкой
    библиотеки (`Finish`, [finish.*])."""

    weights: dict[str, float]  # ключи — схемы отделки (datasets/synthetic/zones.py, Scheme)
    entrance_pad_m: float
    wainscot_m: Range
    corner_m: float
    pier_max_m: float


class Entry(Section):
    porch_p: float


class GableWindows(Section):
    """Окна во фронтоне синтетики (config/synthetic.toml, [facade.gable], gf#321)."""

    share: float               # доля домов с двускатной крышей, у которых они есть; 0 — ни у кого
    count_weights: list[float]  # веса 0, 1, 2, 3 окон на щипцовой стене
    sill_m: tuple[float, float]  # низ окна над карнизом, от и до
    shapes: dict[VariantKind, float] = {}  # вид окна во фронтоне по форме → вес (gf#319)


class FacadeRules(Section):
    windows: Windows
    door: Door
    trim: TrimWeights
    cornice: Cornice
    finish: FinishRules
    entry: Entry
    gable: GableWindows


class Build(Section):
    val_share: float


class Sizes(Section):
    """Профиль размеров дома (config/synthetic.toml, [sizes.*]): значения — на сетке шага."""

    width_m: Range
    depth_m: Range
    floor_height_m: Range
    floor_height_step_m: float
    plinth_m: Range
    window_width_m: Range
    window_step_m: float
    window_widths_m: list[float] | None = None  # ряд ширин окна; нет — сетка от и до с шагом
    # отступ проёма от угла и простенок; нет — как в [openings]
    corner_clear_m: float | None = None
    between_m: float | None = None


class SizeMix(Section):
    real_share: float
    genplan: Sizes
    real: Sizes


class Synthetic(Section):
    """Генератор синтетических домов
    (config/synthetic.toml, `data: Синтетика своим генератором`)."""

    build: Build
    canvas: Canvas
    house: HouseSize
    sizes: SizeMix
    openings: OpeningRules
    partitions: Partitions
    contours: Contours
    spec: SpecRules
    facade: FacadeRules
