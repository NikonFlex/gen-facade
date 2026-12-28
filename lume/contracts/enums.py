"""Закрытые перечисления StrEnum и таблица переходов состояний поиска LUME-2."""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum


class InputFormat(StrEnum):
    """Формат входного плана здания."""

    METRIC_JSON = "metric_json"
    GENPLAN_SVG_PX = "genplan_svg_px"
    RASTER_PX = "raster_px"
    OBJ_3D = "obj_3d"


PIXEL_FORMATS: frozenset[InputFormat] = frozenset(
    {InputFormat.GENPLAN_SVG_PX, InputFormat.RASTER_PX}
)


class PlanMode(StrEnum):
    """Режим постановки задачи генерации фасадов."""

    BLANK_CUBE = "blank_cube"
    WITH_OPENINGS = "with_openings"


class WingRole(StrEnum):
    """Способ примыкания крыла к общей кровле коттеджа."""

    INDEPENDENT = "independent"
    MAIN = "main"
    REAR = "rear"


class ContourShape(StrEnum):
    """Класс геометрии внешнего контура плана."""

    RECTANGLE = "rectangle"
    L_SHAPE = "l_shape"
    U_SHAPE = "u_shape"
    COMPLEX = "complex"


class ScaleOrigin(StrEnum):
    """Источник масштаба входного плана."""

    METRIC_NATIVE = "metric_native"
    DOOR_090_CALIBRATED = "door_090_calibrated"


class BuildingKind(StrEnum):
    """Допустимый тип здания в скоупе LUME-2."""

    COTTAGE = "cottage"


class ForbiddenReason(StrEnum):
    """Причина запретной зоны на стене первого этажа."""

    INTERIOR_PARTITION = "interior_partition"
    STAIR_CORE = "stair_core"


class SiteProvenance(StrEnum):
    """Происхождение данных участка для инсоляционного расчёта."""

    GEOJSON_EXPLICIT = "geojson_explicit"
    ASSUMED_FLAT_FREE = "assumed_flat_free"


class FoliageKind(StrEnum):
    """Тип кроны дерева-препятствия."""

    DECIDUOUS = "deciduous"
    CONIFER = "conifer"


class ViewZoneKind(StrEnum):
    """Тип видовой ориентации фасада."""

    GARDEN = "garden"
    STREET = "street"
    WATER = "water"


class RoomRole(StrEnum):
    """Функциональная роль помещения в графе комнат."""

    LIVING = "living"
    BEDROOM = "bedroom"
    KITCHEN = "kitchen"
    BATHROOM = "bathroom"
    CORRIDOR = "corridor"
    UTILITY = "utility"


class MaterialKind(StrEnum):
    """Закрытый набор из 17 фасадных материалов."""

    PLASTER = "plaster"
    BRICK = "brick"
    TIMBER_CLADDING = "timber_cladding"
    NATURAL_STONE = "natural_stone"
    ARTIFICIAL_STONE = "artificial_stone"
    CONCRETE = "concrete"
    STUCCO = "stucco"
    CLINKER_TILE = "clinker_tile"
    METAL_PANEL = "metal_panel"
    STANDING_SEAM = "standing_seam"
    FIBER_CEMENT = "fiber_cement"
    GLASS = "glass"
    COMPOSITE_PANEL = "composite_panel"
    SLATE = "slate"
    CERAMIC_TILE = "ceramic_tile"
    LOG = "log"
    LIME_WASH = "lime_wash"


class TextureOrientation(StrEnum):
    """Ориентация фактурной раскладки отделки."""

    HORIZONTAL = "horizontal"
    VERTICAL = "vertical"
    GRID = "grid"


class RoofKind(StrEnum):
    """Закрытый набор из 6 типов кровли."""

    GABLE = "gable"
    HIP = "hip"
    FLAT = "flat"
    SHED = "shed"
    MANSARD = "mansard"
    HALF_HIP = "half_hip"


class ShadingClass(StrEnum):
    """Класс затеняющего элемента сцены."""

    ENVELOPE = "envelope"
    ATTACHED = "attached"
    LANDSCAPE = "landscape"


class OpeningShape(StrEnum):
    """Закрытый набор из 8 форм фасадных проёмов."""

    RECTANGULAR = "rectangular"
    ARCHED = "arched"
    ROUND = "round"
    TRIANGULAR = "triangular"
    TRAPEZOID = "trapezoid"
    OVAL = "oval"
    SEGMENTAL = "segmental"
    FRENCH = "french"


class RhythmMode(StrEnum):
    """Режим ритмики вертикальных осей стены."""

    MIRROR = "mirror"
    PERIODIC = "periodic"
    FREE = "free"


class SearchStatus(StrEnum):
    """Состояния жизненного цикла поиска раскладки фасадов."""

    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    CERTIFICATE_INCONCLUSIVE = "certificate_inconclusive"
    NEEDS_INPUT = "needs_input"
    INFEASIBLE_ON_LATTICE = "infeasible_on_lattice"
    CANCELLED = "cancelled"


class SearchEvent(StrEnum):
    """События переходов состояния поиска."""

    START = "start"
    COMPLETE = "complete"
    INCONCLUSIVE = "inconclusive"
    REQUEST_INPUT = "request_input"
    PROVE_INFEASIBLE = "prove_infeasible"
    CANCEL = "cancel"


TERMINAL_SEARCH_STATUSES: frozenset[SearchStatus] = frozenset(
    {
        SearchStatus.COMPLETED,
        SearchStatus.CERTIFICATE_INCONCLUSIVE,
        SearchStatus.NEEDS_INPUT,
        SearchStatus.INFEASIBLE_ON_LATTICE,
        SearchStatus.CANCELLED,
    }
)

SEARCH_TRANSITIONS: Mapping[tuple[SearchStatus, SearchEvent], SearchStatus] = {
    (SearchStatus.QUEUED, SearchEvent.START): SearchStatus.RUNNING,
    (SearchStatus.QUEUED, SearchEvent.CANCEL): SearchStatus.CANCELLED,
    (SearchStatus.RUNNING, SearchEvent.COMPLETE): SearchStatus.COMPLETED,
    (SearchStatus.RUNNING, SearchEvent.INCONCLUSIVE): SearchStatus.CERTIFICATE_INCONCLUSIVE,
    (SearchStatus.RUNNING, SearchEvent.REQUEST_INPUT): SearchStatus.NEEDS_INPUT,
    (SearchStatus.RUNNING, SearchEvent.PROVE_INFEASIBLE): SearchStatus.INFEASIBLE_ON_LATTICE,
    (SearchStatus.RUNNING, SearchEvent.CANCEL): SearchStatus.CANCELLED,
}


def advance_search_status(status: SearchStatus, event: SearchEvent) -> SearchStatus:
    """Атомарный переход состояния поиска строго по таблице SEARCH_TRANSITIONS."""
    key = (status, event)
    if key not in SEARCH_TRANSITIONS:
        raise ValueError(f"недопустимый переход поиска: {status} + {event}")
    return SEARCH_TRANSITIONS[key]


class UncertaintyKind(StrEnum):
    """Источник неопределённости участка, требующий уточнения входа."""

    NEIGHBOR_HEIGHT = "neighbor_height"
    TERRAIN_SLOPE = "terrain_slope"
    NORTH_AZIMUTH = "north_azimuth"
    TREE_CANOPY = "tree_canopy"


class RefusalCode(StrEnum):
    """Типизированные коды отказа конвейера и API веб-студии."""

    INVALID_PLAN = "invalid_plan"
    INVALID_SITE = "invalid_site"
    INVALID_SPEC = "invalid_spec"
    INFEASIBLE = "infeasible"
    CERTIFICATE_INCONCLUSIVE = "certificate_inconclusive"
    NEEDS_INPUT = "needs_input"
    BUDGET_EXCEEDED = "budget_exceeded"


class StyleEvidence(StrEnum):
    """Подтверждение стилевой принадлежности элемента листа."""

    ATTESTED = "attested"
    INFERRED = "inferred"
    USER_OVERRIDE = "user_override"


class RoofStackKind(StrEnum):
    """Вид кровельного стояка или надстройки."""

    CHIMNEY = "chimney"
    VENT_SHAFT = "vent_shaft"
    DECOR_BOX = "decor_box"


class PresentationBiome(StrEnum):
    """Закрытый набор из 12 биомов визуального окружения листа."""

    TEMPERATE_MEADOW = "temperate_meadow"
    PINE_FOREST = "pine_forest"
    BIRCH_GROVE = "birch_grove"
    COASTAL_DUNE = "coastal_dune"
    ALPINE_SLOPE = "alpine_slope"
    STEPPE = "steppe"
    URBAN_COURTYARD = "urban_courtyard"
    SUBURBAN_LAWN = "suburban_lawn"
    RIVERBANK = "riverbank"
    HILLSIDE_TERRACE = "hillside_terrace"
    AUTUMN_PARK = "autumn_park"
    WINTER_SNOW = "winter_snow"


class BenchmarkPanel(StrEnum):
    """Закрытый набор из 5 панелей оценки бенчмарка."""

    PANEL_SYNTHETIC = "panel_synthetic"
    PANEL_REAL_COTTAGE = "panel_real_cottage"
    PANEL_GENPLAN_HANDOFF = "panel_genplan_handoff"
    PANEL_ADVERSARIAL = "panel_adversarial"
    PANEL_HUMAN_STUDY = "panel_human_study"


class OutcomeClass(StrEnum):
    """Закрытый набор из 7 классов исхода прогона бенчмарка."""

    COMPLETED_CERTIFIED = "completed_certified"
    COMPLETED_UNVERIFIED = "completed_unverified"
    CERTIFICATE_INCONCLUSIVE = "certificate_inconclusive"
    NEEDS_INPUT = "needs_input"
    INFEASIBLE_ON_LATTICE = "infeasible_on_lattice"
    TIMEOUT = "timeout"
    REJECTED_INPUT = "rejected_input"


class AblationRowId(StrEnum):
    """Закрытый набор из 13 строк таблицы ablation."""

    TZ_01_PALETTE_LOCK = "tz_01_palette_lock"
    TZ_02_CORNER_PHASE = "tz_02_corner_phase"
    TZ_03_MUNTIN_GRID = "tz_03_muntin_grid"
    TZ_04_ROOF_STACKS = "tz_04_roof_stacks"
    TZ_05_PLINTH_TERRAIN = "tz_05_plinth_terrain"
    TZ_06_RAY_ENVELOPE = "tz_06_ray_envelope"
    TZ_07_LOCAL_SHADING = "tz_07_local_shading"
    TZ_08_CLASS3_SHADE = "tz_08_class3_shade"
    TZ_09_MANDATORY_POOL = "tz_09_mandatory_pool"
    TZ_10_WALL_RHYTHM = "tz_10_wall_rhythm"
    TZ_11_SMC_PROPOSAL = "tz_11_smc_proposal"
    TZ_12_QUICKXPLAIN = "tz_12_quickxplain"
    TZ_13_PORTFOLIO_DIVERSITY = "tz_13_portfolio_diversity"
