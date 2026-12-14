"""Сводки Lab, выдача данных и отчёты."""

from pydantic import BaseModel

from genfacade.models.step1_schema import Step1Response
from genfacade.schema import HouseSpec, Violation
from genfacade.viewer.responses import (
    Identifier,
    PartialSpec,
    Plan,
    RunMeta,
    Step,
    Trace,
    VersionsResponse,
)


class Summary(Identifier):
    date: str
    plan: str
    mode: str
    prompt: str
    versions: int
    style: str
    roof: str
    floors: int | None
    palette: list[str]
    harmony: float | None
    errors: int
    warnings: int
    step1_model: str
    step4_model: str
    has_sheet: bool
    thumb_url: str | None
    input_kind: str
    has_reference: bool


class Runs(BaseModel):
    total: int
    ok: int
    runs: list[Summary]


class FileInfo(Plan):
    url: str


class PlanInput(FileInfo):
    is_raster: bool


class Mesh(FileInfo):
    vertices: int | None = None
    faces: int | None = None
    bbox_m: list[float] = []
    positions: list[list[float]] = []
    triangles: list[list[int]] = []


class Inputs(BaseModel):
    reference_image: FileInfo | None
    plan: PlanInput | None
    model_obj: Mesh | None


class Facade(BaseModel):
    index: int
    length_m: float
    elements: int
    zones: int


class Detail(BaseModel):
    summary: Summary
    meta: RunMeta
    spec: HouseSpec | PartialSpec
    history: VersionsResponse
    steps: list[Step]
    layout: Trace | None
    violations: list[Violation]
    facades: list[Facade]
    inputs: Inputs
    sheet_svg_url: str | None
    ar_svg_url: str | None
    house3d_url: str | None
    ifc_url: str | None
    dxf_url: str | None


class TrainingExample(Identifier):
    mode: str
    lang: str
    prompt: str
    response: Step1Response


class Sample(Identifier):
    source: str
    split: str
    style: str
    roof: str
    floors: int
    openings: int
    preview_url: str
    house3d_url: str


class Stroim(Identifier):
    facades: int
    plans: int
    marked: bool
    thumb_url: str
    house3d_url: str
    sheet_svg_url: str | None


class Datasets(BaseModel):
    source: str
    counts: dict[str, int]
    total: int
    offset: int
    limit: int
    items: list[TrainingExample | Sample | Stroim]


class CatalogItem(Plan):
    title: str
    house3d_url: str
    palette: list[str] = []
    harmony: float | None = None
    meta: str | None = None
    image_url: str | None = None


class Section(Identifier):
    title: str
    items: list[CatalogItem]


class Catalog(BaseModel):
    sections: list[Section]


class Table(Plan):
    markdown: str


class LossPoint(BaseModel, extra="allow"):
    epoch: float | None = None
    loss: float


class Curve(Plan):
    points: list[LossPoint]


class Metrics(BaseModel):
    step1_tables: list[Table]
    loss_curves: list[Curve]
    reference_tables: list[Table]
    doc_tables: list[Table]
