"""Геометрия render.house3d в ответах смотрелки."""

from pydantic import BaseModel

from genfacade.config import TrimLook
from genfacade.config.library_cfg import PbrSurface
from genfacade.schema import ElementClass, Point, Polygon, ZoneRole

Face = list[tuple[float, float, float]]


class Swatch(BaseModel):
    svg: str
    width_m: float
    height_m: float


class Box(BaseModel):
    x0: float
    y0: float
    x1: float
    y1: float


class Muntin(BaseModel):
    scheme: str | None
    segments: list[list[float]]


class Leaf(BaseModel):
    shape: str
    cols: int
    rows: int
    inset: float
    side_share: float
    box: list[float]
    segments: list[list[float]]


class Opening(Box):
    cls: ElementClass
    outline: Polygon
    reveal_m: float
    frame_m: float
    cols: int
    rows: int
    muntin: Muntin | None
    door_style: str | None
    door: Leaf | None
    frame_color: str
    door_color: str | None
    has_glass: bool
    glass: list[tuple[float, float, float, float]]
    has_sill: bool


class Finish(Box):
    cls: ElementClass | None
    color: str
    material: str | None
    shape: str | None


class TrimPiece(Finish):
    width_m: float
    rise_m: float
    project_m: float
    face_m: float
    side: str | None
    outer: Polygon | None = None
    hole: Polygon | None = None


class Relief(Finish):
    profile: Polygon = []
    id: str | None = None
    depth: float
    role: ZoneRole | None
    steps: int | None
    foot: float | None
    flush_left: bool = False


class WallZone(BaseModel):
    role: ZoneRole
    material: str
    color: str
    kind: str | None
    outer: Polygon
    holes: list[Polygon]


class Decor(BaseModel):
    part: str
    points: Polygon
    depth: float
    color: str


class Wall3d(BaseModel):
    side: int
    left: Point
    right: Point
    normal: Point
    length_m: float
    convex_left: bool
    height_m: float
    outline: Polygon | None
    material: str | None
    color: str
    openings: list[Opening]
    trims: list[TrimPiece]
    decor_kind: str | None
    decor: list[Decor]
    zones: list[WallZone]
    svg: str
    relief: list[Relief]
    glazing: list[Polygon]


class Slab(BaseModel):
    shape: Polygon
    height_m: float


class Prism(BaseModel):
    footprint: Polygon
    z0: float
    z1: float
    color: str


class Roof3d(BaseModel):
    faces: list[Face]
    above: list[Face]
    flat: Polygon | None
    color: str | None
    wall: str | None
    material: str | None
    wall_material: str | None
    windows: list[Face] = []
    slabs: list[Slab] = []
    glass: str | None = None
    thickness_m: float
    board_color: str
    fascia_m: float
    fascia_depth_m: float
    ridge_w_m: float
    ridge_h_m: float
    skylight_frames: list[Face]
    skylights: list[Face]
    step_cornices: list[Prism] = []


class Deck(Prism):
    kind: str | None
    tint: str | None


class Beam(BaseModel):
    a: Point
    b: Point
    za: float
    zb: float
    color: str


class Member(Beam):
    group: str
    part: str
    ta: float
    tb: float


class Gutter(Beam):
    z: float
    size: float


class Pipe(BaseModel):
    center: Point
    elbow: Point
    z_top: float
    diameter: float
    color: str
    radius: float
    path: Face
    funnel: list[float]


class Awning(BaseModel):
    origin: Point
    x_axis: Point
    sweep: Point
    length: float
    profile: Polygon
    material: str | None
    color: str | None


class Post(BaseModel):
    center: Point
    size: float
    z1: float
    color: str
    u: Point


class Items(BaseModel):
    chimneys: list[Prism]
    gutters: list[Gutter]
    pipes: list[Pipe]
    awnings: list[Awning]
    awning_faces: list[Face]
    awning_gables: list[Face]
    decks: list[Deck]
    posts: list[Post]
    columns: list[Member]
    rails: list[Member]


class Pbr(BaseModel):
    grain: dict[str, str]
    surface: dict[str, PbrSurface]


class House3dResponse(BaseModel):
    corners: Polygon
    eaves_m: float
    trim: TrimLook
    walls: list[Wall3d]
    roof: Roof3d
    items: Items
    swatches: dict[str, Swatch]
    kinds: dict[str, str]
    pbr: Pbr
    style: str
    environment: str
