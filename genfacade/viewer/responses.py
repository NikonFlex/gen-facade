"""Контракт JSON смотрелки. Необязательные поля старых трасс не дописываются при чтении."""

from pydantic import BaseModel, Field

from genfacade import config
from genfacade.models import spec_form
from genfacade.schema import (
    Description,
    HouseSpec,
    HouseTrim,
    Mode,
    Roof,
    RoofKind,
    RunOutcome,
    Violation,
    WallDecorKind,
    WindowGrid,
)
from genfacade.viewer.house_response import House3dResponse


class ModeChoice(config.ModeLabel):
    value: Mode


class OptionsResponse(BaseModel):
    modes: list[ModeChoice]
    default_mode: Mode
    house3d: config.House3d
    palette_role: dict[str, str]
    cls: dict[str, str]
    role: dict[str, str]
    variant: dict[str, str]
    roof: dict[RoofKind, str]
    outcome: dict[RunOutcome, config.OutcomeLabel]
    style: dict[str, str]
    trim: dict[str, str]
    shape: dict[str, str]
    kind: dict[str, str]
    color: dict[str, str]
    window_grid: dict[WindowGrid, str]
    sill: dict[str, str]
    canopy: dict[str, str]
    wall_decor: dict[WallDecorKind, str]
    door: dict[str, str]
    shutters: dict[str, str]
    casing: dict[str, str]
    none: str


class StudioResponse(BaseModel):
    ar_svg: bool


class Plan(BaseModel):
    name: str


class StudioPlan(Plan):
    title: str
    url: str


class Identifier(BaseModel):
    id: str


class HouseFacts(BaseModel):
    floors: int
    roof: RoofKind
    walls: str
    color: str | None
    sides: int | None


class RefusalDetail(BaseModel):
    code: str
    text: str
    detail: str | list[str]


class RunInfo(Identifier):
    date: str | None
    text: str | None
    mode: Mode | None


class RunCard(RunInfo):
    thumb: str | None
    source: str
    model: str | None
    outcome: RunOutcome
    errors: int | None
    warnings: int | None
    refusal: RefusalDetail | None
    house: HouseFacts | None


class Step(BaseModel):
    n: int
    title: str | None = None
    file: str | None = None
    json_file: str | None = Field(None, alias="json")
    svg: str | None = None


class Attempt(BaseModel, extra="allow"):
    seed: int | None = None
    wall: int | None = None
    bad_wall: int | None = None
    error: str | None = None
    words: str | None = None


class Trace(BaseModel, extra="allow"):
    model: str
    attempts: list[Attempt | int]
    parts: dict[str, "Trace"] | None = None


class SampleInfo(Identifier):
    source: str
    split: str
    texts: list[Description]


class StoredRequest(BaseModel, extra="allow"):
    plan: str | None = None
    text: str | None = None
    mode: Mode | None = None


class RunMeta(StoredRequest):
    date: str | None = None
    source: str | None = None
    request: StoredRequest | None = None
    input: str | None = None
    input_obj: str | None = None
    source_obj: str | None = None
    reference_image: str | None = None
    tokens: str | None = None
    git_sha: str | None = None
    genfacade: str | None = None
    sample: SampleInfo | None = None
    steps: list[Step] = []
    layout: Trace | None = None
    sheet_json: str | None = None
    preview: str | None = None
    plan_input: str | None = None
    errors: int | None = None
    warnings: int | None = None
    refusal: RefusalDetail | None = None
    violations: str | None = None
    revision: int | None = None
    generation_id: str | None = None


class PipelineRun(RunInfo):
    plan: str | None


class PartialSpec(BaseModel, extra="allow"):
    """Ранние трассы сохраняли только часть параметров."""

    floors: int | None = None
    style: str | None = None


class LegacyViolation(BaseModel, extra="allow"):
    code: str
    side: int | None = None


class SpecPart(BaseModel):
    spec: HouseSpec | PartialSpec
    colors: dict[str, str | None]


class ModelPart(BaseModel):
    file: str
    name: str | None
    attempts: int
    facades: int
    elements: int
    zones: int


class CheckPart(BaseModel):
    file: str
    errors: int
    warnings: int
    openings: int
    violations: list[Violation | LegacyViolation]


class PipelineViewResponse(BaseModel):
    run: PipelineRun
    plan_svg: str | None
    spec: SpecPart | None
    model: ModelPart | None
    check: CheckPart | None


class Version(BaseModel):
    version: int
    prompt: str = ""
    reply: str = ""
    unsupported: list[str] = []
    timestamp: str | None = None
    step1_fallback: bool | None = None
    reference_file: str | None = None


class VersionsResponse(BaseModel):
    current: int
    versions: list[Version]
    generation_id: str | None = None


class Rendered(BaseModel):
    svg: str
    house3d: House3dResponse
    harmony_score: float


class Restored(Rendered):
    version: int
    versions: list[Version]


class EditBundleResponse(Restored):
    reply: str
    unsupported: list[str]
    step1_fallback: bool
    changed: bool
    environment: str | None


class ReferenceBundle(EditBundleResponse):
    palette_similarity: float


class Choice(BaseModel):
    value: str
    title: str


class RestyleOptions(BaseModel):
    styles: list[Choice]
    window_grid: list[Choice]
    roof_kind: list[Choice]
    door: list[Choice]
    shutters: list[Choice]
    casing: list[Choice]


class PaletteItem(BaseModel):
    role: str
    kind: str
    color: str


class SpecSummary(BaseModel):
    style: str
    trim: HouseTrim
    roof: Roof


class RestyleResponse(Rendered):
    palette: list[PaletteItem]
    accent_trim: str | None
    spec_summary: SpecSummary


class NewHouse(BaseModel):
    choices: spec_form.Choices
    shapes: list[str]


class Form(BaseModel):
    form: spec_form.HouseForm
    colors: dict[str, str | None]


class ReviewMark(BaseModel):
    ok: bool
    why: str


class ReviewItem(BaseModel):
    mode: Mode
    house: str
    slots: int
    done: bool
    marks: dict[int, ReviewMark | None]


class ReviewResponse(BaseModel):
    folder: str | None
    items: list[ReviewItem]
    reference: bool | None = None
    modes: int | None = None


class Saved(BaseModel):
    saved: bool
    done: bool


class VoteResponse(Saved):
    duplicate: bool


class StudyResponse(BaseModel):
    total: int
    done: bool | None = None
    pair_id: str | None = None
    index: int | None = None
    left_url: str | None = None
    right_url: str | None = None
