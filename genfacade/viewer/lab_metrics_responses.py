"""Pydantic-схемы ответов для маршрутов `/api/lab/metrics/*` (gf#739)."""

from enum import StrEnum

from pydantic import BaseModel


class MetricsMode(StrEnum):
    BLIND = "blind"
    WITH_OPENINGS = "with_openings"


class BlenderMethod(StrEnum):
    BLENDER = "blender"
    GPT = "gpt"


class MethodMeta(BaseModel):
    id: str
    label: str
    is_reference: bool


class MethodSliceRow(BaseModel):
    method: str
    label: str
    is_reference: bool
    total: int
    pass_count: int
    fail_count: int
    refused_count: int
    pass_pct: float
    pass_ci_low: float
    pass_ci_high: float
    window_f1: float
    upper_f1: float
    door_f1: float
    windows: int
    panoramic: int
    slope: int
    unique_sizes_mm: int | None = None
    on_floor: int | None = None
    fid: float | None = None
    fid_ci: list[float] | None = None
    kid: float | None = None
    kid_ci: list[float] | None = None
    c2st: float | None = None
    c2st_ci: list[float] | None = None
    group_loo_c2st: float | None = None
    group_loo_c2st_ci: list[float] | None = None
    opening_fid: float | None = None
    opening_fid_ci: list[float] | None = None
    opening_kid: float | None = None
    opening_kid_ci: list[float] | None = None


class SliceTable(BaseModel):
    count: int
    rows: list[MethodSliceRow]
    best: dict[str, list[str]]
    paired_headers: list[str] = []
    paired_rows: list[list[str]] = []


class ModeSlices(BaseModel):
    slices: dict[str, SliceTable]


class Test64Summary(BaseModel):
    available: bool
    total_houses: int
    methods: list[MethodMeta]
    has_opening_only: bool
    modes: dict[str, ModeSlices]


class MediaAvailability(BaseModel):
    has_sheet: bool = False
    has_3d: bool = False
    has_preview: bool = False
    refused: bool = False


class HouseMethodInfo(MediaAvailability):
    status: str
    window_f1: float
    door_f1: float
    fails: list[str]
    refusal_code: str | None = None
    refusal_text: str | None = None
    has_json: bool
    has_svg: bool
    has_png: bool


class HouseModeInfo(BaseModel):
    gpt_status: str
    manual_status: str
    gpt_better: bool
    gpt_refused: bool
    manual_fail: bool
    methods: dict[str, HouseMethodInfo]


class HouseIndexEntry(BaseModel):
    id: str
    origin: str
    modes: dict[str, HouseModeInfo]


class BlenderHouseEntry(BaseModel):
    id: str
    width_m: int
    depth_m: int
    floors: int
    roof: str
    has_blender: bool
    has_gpt: bool


class Blender12Summary(BaseModel):
    available: bool
    total: int
    summary_headers: list[str]
    summary_rows: list[list[str]]
    houses: list[BlenderHouseEntry]


class DiffusionSummary(BaseModel):
    fail_headers: list[str]
    fail_rows: list[list[str]]
    methods: list[str]


class PhotoConditionScore(BaseModel):
    has_preview: bool = False
    image_url: str
    clipscore: float | None = None
    aesthetic: float | None = None
    pick_probability: float | None = None
    hpsv2: float | None = None


class PhotoHouseEntry(BaseModel):
    id: str
    prompt: str
    has_plan_mask: bool = False
    has_gpt_mask: bool = False
    plan_mask_url: str
    gpt_mask_url: str
    conditions: dict[str, PhotoConditionScore]


class Photo3Summary(BaseModel):
    available: bool
    summary_headers: list[str]
    summary_rows: list[list[str]]
    houses: list[PhotoHouseEntry]


class Step1Summary(BaseModel):
    exam_headers: list[str]
    exam_rows: list[list[str]]
    text_headers: list[str]
    text_rows: list[list[str]]


class E2ECaseEntry(MediaAvailability):
    id: str
    plan: str
    footprint: str
    prompt: str
    sides_openings: str
    spec_summary: str
    validator: str
    facadebench: str
    passed: bool
    time_s: str


class E2E17Summary(BaseModel):
    runner: str = "cpu"
    total: int
    passed: int
    cases: list[E2ECaseEntry]


class CheckCatalogItem(BaseModel):
    id: str
    title: str
    group: str
    tier: str
    hard: bool
    unit: str


class FacadeBenchSummary(BaseModel):
    profile: str
    total_checks: int
    checks: list[CheckCatalogItem]
    pass_sensitivity_headers: list[str]
    pass_sensitivity_rows: list[list[str]]
    defects_headers: list[str]
    defects_rows: list[list[str]]


class TwoAfcSummary(BaseModel, extra="allow"):
    status: str
    panel24_pairs: int = 0
    panel32_pairs: int = 0
    davidson_bt: list[dict[str, object]] = []
    non_raster_roc_auc: float | None = None
    krippendorff_alpha: float | None = None
    itt_vs_conditional: list[dict[str, object]] = []
    note: str = ""


class MetricsHubResponse(BaseModel):
    schema_version: int
    test64: Test64Summary
    houses: list[HouseIndexEntry]
    blender12: Blender12Summary
    diffusion: DiffusionSummary
    photo3: Photo3Summary
    step1: Step1Summary
    e2e17: E2E17Summary
    facadebench: FacadeBenchSummary
    two_afc: TwoAfcSummary


class SideMetricsSummary(BaseModel):
    method: str
    status: str
    window_f1: float | None = None
    door_f1: float | None = None
    fails: list[str] = []
    refusal_code: str | None = None
    refusal_text: str | None = None
    refusal_detail: str | None = None
    has_svg: bool = False
    has_3d: bool = False
    has_png: bool = False


class CheckDiffRow(BaseModel):
    id: str
    title: str
    group: str
    hard: bool
    unit: str
    left_status: str
    left_value: str
    left_issues: list[str]
    right_status: str
    right_value: str
    right_issues: list[str]
    changed: bool


class HouseDiffResponse(BaseModel):
    house_id: str
    mode: str
    left: SideMetricsSummary
    right: SideMetricsSummary
    total_checks: int
    changed_checks: int
    checks: list[CheckDiffRow]
