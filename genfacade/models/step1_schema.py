"""Контракт шага 1 для создания, итеративных правок и честного отказа (gf#573).

Единая схема ответа `Step1Response` описывает минимальную дельту параметров дома (`Step1Patch`),
точечные операции со стенами (`WallOp`), список неподдерживаемых пожеланий (`unsupported`) и
человекочитаемый ответ (`reply`). Эта же схема служит целевым форматом для обучения LoRA шага 1.
"""

from enum import StrEnum

from pydantic import Field

from genfacade.schema import (
    NONE_KIND,
    ColumnStyle,
    DeckMaterial,
    ElementClass,
    FacadeSheet,
    LayoutHints,
    Model,
    PaletteRole,
    PorchKind,
    RailingStyle,
    RoofKind,
    WallDecorKind,
    WorldSide,
)

HEX_COLOR_PATTERN = r"^#[0-9a-fA-F]{6}$"
SIDE_CODE: dict[WorldSide, str] = {
    WorldSide.NORTH: "N",
    WorldSide.SOUTH: "S",
    WorldSide.EAST: "E",
    WorldSide.WEST: "W",
}


class DoorKind(StrEnum):
    """Девять видов полотна двери из `config/derive.toml` (gf#318, gf#511)."""

    PLAIN = "plain"
    PANEL6 = "panel6"
    DOUBLE = "double"
    SIDELIGHTS = "sidelights"
    CRAFTSMAN_GLASS = "craftsman_glass"
    MODERN_STRIP = "modern_strip"
    SCANDI_TOP_GLASS = "scandi_top_glass"
    ARCHED_PLANK = "arched_plank"
    COLONIAL_TRANSOM = "colonial_transom"


class WallOpKind(StrEnum):
    """Точечная операция над проёмами выбранной стороны дома."""

    REGENERATE_SIDE = "regenerate_side"
    MAKE_BLIND = "make_blind"
    MAKE_PANORAMIC = "make_panoramic"


class WallOp(Model):
    """Операция над одной стороной (`N`/`S`/`E`/`W`) или всеми сторонами (`all`)."""

    kind: WallOpKind
    side: str = Field(default="all", pattern=r"^(N|S|E|W|all)$")


class PorchPatch(Model):
    """Дельта настроек крытой террасы/крыльца."""

    enabled: bool | None = None
    roof_kind: PorchKind | RoofKind | None = None
    columns: ColumnStyle | None = None
    railings: RailingStyle | None = None
    deck: DeckMaterial | None = None


class MaterialPatch(Model):
    """Дельта одного материала палитры: вид и/или цвет `#rrggbb`."""

    kind: str | None = None
    color: str | None = Field(default=None, pattern=HEX_COLOR_PATTERN)


class Step1Patch(LayoutHints):
    """Минимальная дельта всех поддерживаемых параметров дома на шаге 1."""

    style: str | None = None
    environment: str | None = None
    floors: int | None = Field(default=None, ge=1, le=3)
    wing_floors: int | None = Field(default=None, ge=1, le=3)
    roof_kind: RoofKind | None = None
    roof_pitch_deg: float | None = Field(default=None, ge=0.0, le=65.0)
    gable_over_entrance: bool | None = None
    materials: dict[PaletteRole, MaterialPatch] = Field(default_factory=dict)
    vivid_palette: bool | None = None
    accent_trim: str | None = Field(default=None, pattern=HEX_COLOR_PATTERN)
    door_kind: DoorKind | None = None
    shutters: bool | None = None
    casing: bool | None = None
    canopy: str | None = None
    wall_decor: WallDecorKind | None = None
    porch_roof: PorchPatch | None = None
    gutters: bool | None = None
    chimneys: int | None = Field(default=None, ge=0, le=3)
    skylights: int | None = Field(default=None, ge=0, le=6)
    dormers: int | None = Field(default=None, ge=0, le=4)

    def is_empty(self) -> bool:
        """True, если ни одно поле патча не задано."""
        if self.materials:
            return False
        for name in type(self).model_fields:
            if name != "materials" and getattr(self, name) is not None:
                return False
        return True


class Step1Response(Model):
    """Полный ответ шага 1: патч параметров, операции со стенами, отказы и реплика в чат."""

    patch: Step1Patch = Field(default_factory=Step1Patch)
    wall_ops: list[WallOp] = Field(default_factory=list)
    unsupported: list[str] = Field(default_factory=list)
    reply: str = ""
    # Служебный признак конкретного вызова, вне JSON-контракта обучающих ответов.
    _fallback: bool = False

    @property
    def fallback(self) -> bool:
        return self._fallback


def extract_step1_state(sheet: FacadeSheet) -> dict[str, object]:
    """Компактный JSON текущего состояния дома: подаётся на вход шага 1 при редактировании."""
    spec = sheet.spec
    sides = []
    for facade in sheet.facades:
        world = WorldSide.of(facade.side.orientation)
        windows = sum(1 for e in facade.elements if e.cls is ElementClass.WINDOW)
        doors = sum(1 for e in facade.elements if e.cls is ElementClass.DOOR)
        sides.append({
            "index": facade.side.index,
            "world_side": world.value,
            "code": SIDE_CODE[world],
            "length_m": round(facade.side.length_m, 2),
            "has_entrance": facade.side.has_entrance,
            "windows": windows,
            "doors": doors,
        })
    return {
        "style": spec.style,
        "floors": spec.floors,
        "wing_floors": spec.wing_floors,
        "roof_kind": spec.roof.kind.value,
        "roof_pitch_deg": spec.roof.pitch_deg,
        "gable_over_entrance": spec.gable_over_entrance,
        "materials": {m.id: {"kind": m.kind, "color": m.color} for m in spec.materials},
        "accent_trim": spec.accent_trim,
        "glazing_density": spec.glazing_density,
        "front_symmetry": spec.front_symmetry,
        "window_grid": spec.window_grid,
        "door_kind": spec.trim.door,
        "shutters": spec.trim.shutters != NONE_KIND,
        "casing": spec.trim.casing != NONE_KIND,
        "canopy": spec.trim.canopy,
        "porch_roof": bool(spec.porch_roofs),
        "gutters": spec.gutters,
        "chimneys": len(spec.chimneys),
        "skylights": spec.skylights,
        "dormers": len(spec.dormers),
        "sides": sides,
    }
