"""Контракты каталога, правил, наборов данных и разметки."""

from enum import StrEnum

from pydantic import BaseModel

from genfacade import config
from genfacade.config import viewer_cfg
from genfacade.datasets import manual, markup_edit
from genfacade.schema import CheckState, PaletteRole, Polygon, RejectReason
from genfacade.viewer.house_response import House3dResponse
from genfacade.viewer.responses import Identifier, Plan


class Fact(BaseModel):
    label: str
    value: str


class Item(Plan):
    title: str
    group: str
    words: list[str]
    shared: list[str]
    source: str
    facts: list[Fact]
    image: str


class Section(Identifier):
    title: str
    note: str
    words: list[str]
    count: int
    items: list[Item]


class Catalog(BaseModel):
    sections: list[Section]


class Illustration(BaseModel):
    url: str
    good: bool
    caption: str


class Rule(Identifier):
    title: str
    text: str
    holds: str
    value: float
    unit: str
    guideline: str | None
    rule: str | None
    sources: list[config.GuidelineSource]
    images: list[Illustration]


class Share(BaseModel):
    label: str
    n: int
    share: float


class Shares(BaseModel):
    of: int
    attrs: dict[str, list[Share]]


class Origin(Plan):
    marked: int
    built: int
    waiting: int


class Dataset(config.DataSetLabel):
    source: str
    role_title: str
    samples: int | None
    walls: int | None
    blind_walls: int | None
    splits: dict[str, int]
    elements: int | None
    date: str | None
    examples: list[str]
    shares: Shares
    rejected: dict[str, int] | None
    origins: list[Origin] | None


class Overview(BaseModel):
    sets: list[Dataset]
    attrs: dict[str, str]


class SampleId(Identifier):
    split: str


class Listing(BaseModel):
    source: str
    title: str
    page: int
    pages: int
    per_page: int
    total: int
    splits: dict[str, int]
    items: list[SampleId]


class Manifest(BaseModel, extra="allow"):
    ids: list[str]
    source: str | None = None
    samples: int | None = None
    splits: dict[str, int] = {}
    walls: int | None = None
    blind_walls: int | None = None
    elements: dict[str, int] = {}
    date: str | None = None
    git_sha: str | None = None


class Counts(BaseModel):
    total: int
    checked: int
    left: int
    median_seconds: float | None


class QueueItem(Identifier):
    state: CheckState
    reason: RejectReason | None
    seconds: float | None


class EditorMark(config.MarkStyle):
    field: str


class Control(StrEnum):
    """Поле панели дома: список видов, число или флажок (в ответе страницы — `type`)."""

    SELECT = "select"
    NUMBER = "number"
    FLAG = "flag"


class HouseControl(Plan):
    type: Control
    label: str
    choices: list[str] | None = None
    empty: bool | None = None
    step: float | None = None


class EditorLabels(config.MarkupLabels):
    # Подписи полей дома уже вложены в отдельные элементы управления.
    house: dict[str, str] = {}
    cls: dict[str, str]


class EditorOptions(BaseModel):
    colors: viewer_cfg.MarkupColors
    labels: EditorLabels
    add_classes: list[str]
    default_size_m: dict[str, list[float]]
    house3d: config.House3d
    min_box_m: float
    build_height_px: int
    build_delay_ms: int
    view_pad_m: float
    mark_depth_step_m: float
    zone: config.ZoneStyle
    marks: dict[str, EditorMark]
    choices: dict[str, list[str]]
    porch_kind: list[list[str]]
    variant_kinds: dict[str, list[str]]
    house_form: list[HouseControl]


class QueueProgress(BaseModel):
    next: str | None
    counts: Counts


class Queue(QueueProgress):
    folder: str
    items: list[QueueItem]
    options: EditorOptions


class Assembly(BaseModel):
    ok: bool
    detail: str


class DecisionResponse(QueueProgress):
    state: CheckState
    seconds: float | None
    assembly: Assembly


class Geometry(BaseModel):
    ground: float
    floor: float
    tops: list[float]
    pt_per_unit: float
    px_per_m: float


SideMark = manual.ChimneyMark | manual.DormerMark | manual.SkylightMark | manual.PorchRoofMark


class Side(BaseModel):
    view: str
    page: int
    image: str
    size: list[float]
    wall: list[float]
    geometry: Geometry
    ink: list[float]
    elements: list[manual.Mark]
    zones: list[manual.ZoneMark]
    outline: Polygon | None
    roof: list[Polygon]
    eaves: list[manual.EavesMark]
    marks: dict[str, list[SideMark]]


class OpenHouse(Identifier):
    text: str
    unit: manual.Unit
    state: CheckState
    reason: RejectReason | None
    note: str
    sides: list[Side]
    house: markup_edit.HouseEdit
    roles: list[PaletteRole]


class Preview(BaseModel):
    geometry: list[Geometry]
    roles: list[PaletteRole]


class Build(BaseModel):
    sheet: str
    house3d: House3dResponse
    plan: str
    plan_sides: int
    source_plan: str
