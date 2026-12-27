"""Проектные палитры и предпочтения по карточкам docs/research/styles.md."""

from functools import cache
from typing import NamedTuple, Self

from pydantic import BaseModel, Field, model_validator

from lume.contracts.base import FROZEN_CONFIG
from lume.contracts.detailing import (
    ColumnKind,
    DecorElementKind,
    DoorKind,
    PedimentKind,
    RailingKind,
    ShutterKind,
    TrimKind,
)
from lume.contracts.enums import (
    MaterialKind,
    OpeningShape,
    RoofKind,
    RoofStackKind,
    TextureOrientation,
)
from lume.contracts.inputs import OklchColor, PaletteSpec, TextureSpec
from lume.contracts.style_registry import load_style_registry


class StyleArchitecturalRule(BaseModel):
    model_config = FROZEN_CONFIG

    profile_id: int = Field(ge=1, le=24)
    label: str
    palette: PaletteSpec
    roof_material: MaterialKind
    roof_color: OklchColor
    plinth_material: MaterialKind
    plinth_color: OklchColor
    frame_color: OklchColor
    trim_color: OklchColor
    shutter_color: OklchColor
    texture: TextureSpec
    preferred_roofs: tuple[RoofKind, ...] = Field(min_length=1)
    preferred_window_shapes: tuple[OpeningShape, ...] = Field(min_length=1)
    accent_window_shape: OpeningShape
    main_door_kind: DoorKind
    trim_kind: TrimKind
    shutter_kind: ShutterKind
    pediment_kind: PedimentKind
    upper_storey_distinct_material: bool
    decor_kinds: tuple[DecorElementKind, ...]
    porch_column_kind: ColumnKind
    porch_railing_kind: RailingKind
    default_stack_kind: RoofStackKind

    @model_validator(mode="after")
    def _validate_profile(self) -> Self:
        if self.label != _labels()[self.profile_id - 1]:
            raise ValueError("Название профиля расходится с реестром")
        p = self.palette
        if (p.primary_pct, p.secondary_pct, p.accent_pct) != (60, 30, 10):
            raise ValueError("Для стилевого профиля нужны доли 60, 30 и 10 процентов")
        return self


@cache
def _labels() -> tuple[str, ...]:
    profiles = load_style_registry().profiles
    return tuple(p.label for p in sorted(profiles, key=lambda p: p.profile_id))


def _color(lightness: float, chroma: float, hue: float) -> OklchColor:
    return OklchColor(lightness=lightness, chroma=chroma, hue_deg=hue)


# Проектные оттенки по словесным описаниям, без претензии на обмер краски.
_WHITE = _color(0.96, 0.009, 90)
_CREAM = _color(0.90, 0.035, 87)
_SAND = _color(0.79, 0.055, 78)
_LIMESTONE = _color(0.83, 0.028, 85)
_GRANITE = _color(0.52, 0.012, 245)
_ZINC = _color(0.66, 0.017, 240)
_SLATE = _color(0.36, 0.02, 250)
_COAL = _color(0.23, 0.008, 240)
_OAK = _color(0.65, 0.09, 68)
_CEDAR = _color(0.55, 0.085, 53)
_WALNUT = _color(0.35, 0.052, 50)
_RUSSET = _color(0.47, 0.107, 33)
_CLAY = _color(0.59, 0.125, 42)
_OCHRE = _color(0.81, 0.106, 85)
_YELLOW = _color(0.85, 0.155, 94)
_FOREST = _color(0.39, 0.065, 152)
_SAGE = _color(0.61, 0.049, 132)
_SEA = _color(0.49, 0.065, 195)
_GLASS = _color(0.72, 0.035, 226)

type _Finish = tuple[MaterialKind, OklchColor]


def _palette(primary: _Finish, secondary: _Finish, accent: _Finish) -> PaletteSpec:
    return PaletteSpec(
        primary_pct=60,
        secondary_pct=30,
        accent_pct=10,
        primary_material=primary[0],
        secondary_material=secondary[0],
        accent_material=accent[0],
        primary_color=primary[1],
        secondary_color=secondary[1],
        accent_color=accent[1],
    )


def _texture(pitch: float, direction: TextureOrientation, cols: int, rows: int) -> TextureSpec:
    return TextureSpec.model_validate(
        dict(
            pitch_m=pitch,
            orientation=direction,
            corner_phase_m=0,
            muntin_cols=cols,
            muntin_rows=rows,
        )
    )


class _Joinery(NamedTuple):
    frame: OklchColor
    trim: OklchColor
    shutter: OklchColor


class _Opening(NamedTuple):
    door: DoorKind
    trim: TrimKind
    shutter: ShutterKind
    pediment: PedimentKind


class _Recipe(NamedTuple):
    palette: PaletteSpec
    roof: _Finish
    plinth: _Finish
    joinery: _Joinery
    texture: TextureSpec
    roofs: tuple[RoofKind, ...]
    windows: tuple[OpeningShape, ...]
    accent: OpeningShape
    opening: _Opening
    distinct_upper: bool
    decor: tuple[DecorElementKind, ...]
    column: ColumnKind
    railing: RailingKind
    stack: RoofStackKind


def _rule(profile_id: int, recipe: _Recipe) -> StyleArchitecturalRule:
    return StyleArchitecturalRule(
        profile_id=profile_id,
        label=_labels()[profile_id - 1],
        palette=recipe.palette,
        roof_material=recipe.roof[0],
        roof_color=recipe.roof[1],
        plinth_material=recipe.plinth[0],
        plinth_color=recipe.plinth[1],
        frame_color=recipe.joinery.frame,
        trim_color=recipe.joinery.trim,
        shutter_color=recipe.joinery.shutter,
        texture=recipe.texture,
        preferred_roofs=recipe.roofs,
        preferred_window_shapes=recipe.windows,
        accent_window_shape=recipe.accent,
        main_door_kind=recipe.opening.door,
        trim_kind=recipe.opening.trim,
        shutter_kind=recipe.opening.shutter,
        pediment_kind=recipe.opening.pediment,
        upper_storey_distinct_material=recipe.distinct_upper,
        decor_kinds=recipe.decor,
        porch_column_kind=recipe.column,
        porch_railing_kind=recipe.railing,
        default_stack_kind=recipe.stack,
    )


_STONE = MaterialKind.NATURAL_STONE, _GRANITE
_LIGHT_STONE = MaterialKind.NATURAL_STONE, _LIMESTONE
_TILE = MaterialKind.CERAMIC_TILE, _CLAY
_SEAM = MaterialKind.STANDING_SEAM, _SLATE
_DARK_SLATE = MaterialKind.SLATE, _SLATE
_CAST = MaterialKind.CONCRETE, _GRANITE
_GLAZING = MaterialKind.GLASS, _GLASS
_BOARD = MaterialKind.TIMBER_CLADDING, _OAK
_DARK_BOARD = MaterialKind.TIMBER_CLADDING, _WALNUT
_BRICK = MaterialKind.BRICK, _RUSSET
_PLAIN = _Opening(DoorKind.MAIN_ENTRANCE, TrimKind.NONE, ShutterKind.NONE, PedimentKind.NONE)
_CASED = _Opening(DoorKind.MAIN_ENTRANCE, TrimKind.FLAT_CASING, ShutterKind.NONE, PedimentKind.NONE)
_HOODED = _Opening(
    DoorKind.MAIN_ENTRANCE,
    TrimKind.WIDE_MOLDED,
    ShutterKind.NONE,
    PedimentKind.STRAIGHT_HOOD,
)
_PITCHED = (
    RoofKind.GABLE,
    RoofKind.HIP,
)
_CLASSICAL = (
    DecorElementKind.QUOIN_RUST,
    DecorElementKind.PILASTER,
    DecorElementKind.BELT_COURSE,
    DecorElementKind.EAVE_CORNICE,
)
_BOARDS = (DecorElementKind.CORNER_BOARD, DecorElementKind.GABLE_BARGEBOARD)
_HORIZONTAL = (DecorElementKind.BELT_COURSE, DecorElementKind.EAVE_CORNICE)
_RECT = (OpeningShape.RECTANGULAR,)
_FULL = (OpeningShape.RECTANGULAR, OpeningShape.FRENCH)
_GABLE = (RoofKind.GABLE,)
_HIP = (RoofKind.HIP,)
_CHIMNEY = RoofStackKind.CHIMNEY
_VENT = RoofStackKind.VENT_SHAFT

# Ключ совпадает с profile_id. Предпочтения не присваивают свидетельство E или V.
# Если верх выделен, второй материал палитры предназначен для него и поля щипца.
_RECIPES: dict[int, _Recipe] = {
    1: _Recipe(
        _palette((MaterialKind.PLASTER, _WHITE), (MaterialKind.TIMBER_CLADDING, _COAL), _GLAZING),
        (MaterialKind.STANDING_SEAM, _ZINC),
        _CAST,
        _Joinery(_COAL, _WHITE, _COAL),
        _texture(0.6, TextureOrientation.GRID, 1, 1),
        (
            RoofKind.GABLE,
            RoofKind.FLAT,
        ),
        _FULL,
        OpeningShape.FRENCH,
        _PLAIN,
        False,
        (),
        ColumnKind.STEEL_POST,
        RailingKind.GLASS_PARAPET,
        _VENT,
    ),
    2: _Recipe(
        _palette(
            (MaterialKind.METAL_PANEL, _WHITE), _GLAZING, (MaterialKind.COMPOSITE_PANEL, _YELLOW)
        ),
        (MaterialKind.METAL_PANEL, _ZINC),
        _CAST,
        _Joinery(_YELLOW, _ZINC, _COAL),
        _texture(0.9, TextureOrientation.GRID, 1, 1),
        (
            RoofKind.FLAT,
            RoofKind.SHED,
        ),
        _FULL,
        OpeningShape.ROUND,
        _Opening(DoorKind.TERRACE_GLASS, TrimKind.NONE, ShutterKind.NONE, PedimentKind.NONE),
        False,
        (),
        ColumnKind.STEEL_POST,
        RailingKind.GLASS_PARAPET,
        _VENT,
    ),
    3: _Recipe(
        _palette((MaterialKind.CONCRETE, _LIMESTONE), _BOARD, _GLAZING),
        (MaterialKind.CONCRETE, _SAGE),
        _STONE,
        _Joinery(_WALNUT, _OAK, _WALNUT),
        _texture(0.45, TextureOrientation.HORIZONTAL, 1, 1),
        (
            RoofKind.FLAT,
            RoofKind.SHED,
        ),
        _FULL,
        OpeningShape.FRENCH,
        _PLAIN,
        False,
        (),
        ColumnKind.SQUARE_TIMBER,
        RailingKind.SOLID_PARAPET,
        _VENT,
    ),
    4: _Recipe(
        _palette((MaterialKind.NATURAL_STONE, _SAND), (MaterialKind.METAL_PANEL, _ZINC), _BOARD),
        _SEAM,
        _STONE,
        _Joinery(_COAL, _OAK, _COAL),
        _texture(0.3, TextureOrientation.VERTICAL, 1, 1),
        _GABLE,
        (
            OpeningShape.RECTANGULAR,
            OpeningShape.TRIANGULAR,
            OpeningShape.TRAPEZOID,
        ),
        OpeningShape.TRIANGULAR,
        _PLAIN,
        True,
        (DecorElementKind.GABLE_BARGEBOARD,),
        ColumnKind.SQUARE_TIMBER,
        RailingKind.GLASS_PARAPET,
        _VENT,
    ),
    5: _Recipe(
        _palette(
            (MaterialKind.TIMBER_CLADDING, _ZINC), _GLAZING, (MaterialKind.FIBER_CEMENT, _WHITE)
        ),
        _SEAM,
        _CAST,
        _Joinery(_COAL, _WHITE, _SLATE),
        _texture(0.14, TextureOrientation.VERTICAL, 1, 1),
        _GABLE,
        (
            OpeningShape.RECTANGULAR,
            OpeningShape.FRENCH,
            OpeningShape.TRIANGULAR,
        ),
        OpeningShape.TRIANGULAR,
        _CASED,
        True,
        _BOARDS,
        ColumnKind.SQUARE_TIMBER,
        RailingKind.WOOD_BALUSTERS,
        _VENT,
    ),
    6: _Recipe(
        _palette(
            (MaterialKind.TIMBER_CLADDING, _OCHRE),
            (MaterialKind.NATURAL_STONE, _SAND),
            (MaterialKind.TIMBER_CLADDING, _FOREST),
        ),
        _DARK_SLATE,
        _STONE,
        _Joinery(_FOREST, _FOREST, _FOREST),
        _texture(0.15, TextureOrientation.VERTICAL, 2, 2),
        _GABLE,
        _RECT,
        OpeningShape.RECTANGULAR,
        _CASED,
        False,
        (DecorElementKind.CORNER_BOARD,),
        ColumnKind.SQUARE_TIMBER,
        RailingKind.WOOD_BALUSTERS,
        _CHIMNEY,
    ),
    7: _Recipe(
        _palette((MaterialKind.TIMBER_CLADDING, _COAL), (MaterialKind.LOG, _CEDAR), _BOARD),
        _SEAM,
        _CAST,
        _Joinery(_WALNUT, _OAK, _WALNUT),
        _texture(0.065, TextureOrientation.VERTICAL, 1, 2),
        (
            RoofKind.GABLE,
            RoofKind.SHED,
        ),
        _FULL,
        OpeningShape.RECTANGULAR,
        _PLAIN,
        False,
        (DecorElementKind.CORNER_BOARD,),
        ColumnKind.ROUND_LOG,
        RailingKind.WOOD_BALUSTERS,
        _CHIMNEY,
    ),
    8: _Recipe(
        _palette(
            (MaterialKind.PLASTER, _CREAM), _DARK_BOARD, (MaterialKind.TIMBER_CLADDING, _CEDAR)
        ),
        _DARK_SLATE,
        _STONE,
        _Joinery(_WHITE, _OAK, _FOREST),
        _texture(0.2, TextureOrientation.HORIZONTAL, 2, 3),
        _GABLE,
        _RECT,
        OpeningShape.RECTANGULAR,
        _Opening(
            DoorKind.MAIN_ENTRANCE,
            TrimKind.WIDE_MOLDED,
            ShutterKind.BOARD_BATTEN,
            PedimentKind.NONE,
        ),
        True,
        (
            DecorElementKind.FRIEZE_PANEL,
            DecorElementKind.FLOWER_BOX,
            DecorElementKind.CORBEL_BRACKET,
            DecorElementKind.GABLE_BARGEBOARD,
        ),
        ColumnKind.SQUARE_TIMBER,
        RailingKind.CARVED_FLAT,
        _CHIMNEY,
    ),
    9: _Recipe(
        _palette((MaterialKind.LIME_WASH, _CREAM), (MaterialKind.TIMBER_CLADDING, _SLATE), _STONE),
        _TILE,
        _STONE,
        _Joinery(_WHITE, _SLATE, _FOREST),
        _texture(0.6, TextureOrientation.GRID, 2, 2),
        (
            RoofKind.GABLE,
            RoofKind.HALF_HIP,
        ),
        _RECT,
        OpeningShape.RECTANGULAR,
        _CASED,
        False,
        (
            DecorElementKind.TIMBER_BEAM_V,
            DecorElementKind.TIMBER_BEAM_H,
            DecorElementKind.TIMBER_BRACE,
        ),
        ColumnKind.SQUARE_TIMBER,
        RailingKind.WOOD_BALUSTERS,
        _CHIMNEY,
    ),
    10: _Recipe(
        _palette(
            (MaterialKind.LOG, _OAK),
            (MaterialKind.TIMBER_CLADDING, _CEDAR),
            (MaterialKind.TIMBER_CLADDING, _CREAM),
        ),
        (MaterialKind.TIMBER_CLADDING, _WALNUT),
        _STONE,
        _Joinery(_WHITE, _CREAM, _SEA),
        _texture(0.24, TextureOrientation.HORIZONTAL, 2, 3),
        _GABLE,
        _RECT,
        OpeningShape.RECTANGULAR,
        _Opening(
            DoorKind.MAIN_ENTRANCE,
            TrimKind.CARVED_WOOD,
            ShutterKind.PANELED,
            PedimentKind.STRAIGHT_HOOD,
        ),
        False,
        (
            DecorElementKind.FRIEZE_PANEL,
            DecorElementKind.GABLE_BARGEBOARD,
        ),
        ColumnKind.ROUND_LOG,
        RailingKind.CARVED_FLAT,
        _CHIMNEY,
    ),
    11: _Recipe(
        _palette(
            (MaterialKind.PLASTER, _SAND),
            (MaterialKind.STUCCO, _CREAM),
            (MaterialKind.LIME_WASH, _WHITE),
        ),
        (MaterialKind.STANDING_SEAM, _FOREST),
        _LIGHT_STONE,
        _Joinery(_WHITE, _WHITE, _FOREST),
        _texture(0.4, TextureOrientation.HORIZONTAL, 2, 3),
        (
            RoofKind.HIP,
            RoofKind.GABLE,
        ),
        _FULL,
        OpeningShape.FRENCH,
        _Opening(
            DoorKind.DOUBLE_PORTAL, TrimKind.WIDE_MOLDED, ShutterKind.NONE, PedimentKind.TRIANGULAR
        ),
        True,
        _HORIZONTAL,
        ColumnKind.CLASSICAL_ORDER,
        RailingKind.WROUGHT_IRON,
        _CHIMNEY,
    ),
    12: _Recipe(
        _palette((MaterialKind.TIMBER_CLADDING, _CEDAR), _GLAZING, (MaterialKind.LOG, _WALNUT)),
        _SEAM,
        (MaterialKind.ARTIFICIAL_STONE, _GRANITE),
        _Joinery(_WALNUT, _OAK, _SLATE),
        _texture(0.18, TextureOrientation.HORIZONTAL, 1, 2),
        _GABLE,
        (
            OpeningShape.RECTANGULAR,
            OpeningShape.TRAPEZOID,
        ),
        OpeningShape.TRAPEZOID,
        _CASED,
        False,
        (DecorElementKind.GABLE_BARGEBOARD,),
        ColumnKind.ROUND_LOG,
        RailingKind.GLASS_PARAPET,
        _VENT,
    ),
    13: _Recipe(
        _palette((MaterialKind.STUCCO, _CREAM), _LIGHT_STONE, (MaterialKind.PLASTER, _WHITE)),
        _DARK_SLATE,
        _LIGHT_STONE,
        _Joinery(_WHITE, _WHITE, _FOREST),
        _texture(0.45, TextureOrientation.HORIZONTAL, 2, 3),
        _PITCHED,
        _RECT,
        OpeningShape.RECTANGULAR,
        _HOODED,
        False,
        _CLASSICAL,
        ColumnKind.CLASSICAL_ORDER,
        RailingKind.SOLID_PARAPET,
        _CHIMNEY,
    ),
    14: _Recipe(
        _palette((MaterialKind.BRICK, _CLAY), _LIGHT_STONE, (MaterialKind.STUCCO, _WHITE)),
        (MaterialKind.METAL_PANEL, _SLATE),
        _STONE,
        _Joinery(_WALNUT, _WHITE, _FOREST),
        _texture(0.075, TextureOrientation.HORIZONTAL, 2, 4),
        (
            RoofKind.FLAT,
            RoofKind.HIP,
        ),
        (
            OpeningShape.RECTANGULAR,
            OpeningShape.SEGMENTAL,
        ),
        OpeningShape.SEGMENTAL,
        _Opening(
            DoorKind.MAIN_ENTRANCE,
            TrimKind.BRICK_SURROUND,
            ShutterKind.NONE,
            PedimentKind.SEGMENTAL_ARCH,
        ),
        False,
        _CLASSICAL,
        ColumnKind.CLASSICAL_ORDER,
        RailingKind.WROUGHT_IRON,
        _CHIMNEY,
    ),
    15: _Recipe(
        _palette(_BRICK, _LIGHT_STONE, (MaterialKind.CLINKER_TILE, _WALNUT)),
        _DARK_SLATE,
        _STONE,
        _Joinery(_WHITE, _LIMESTONE, _FOREST),
        _texture(0.075, TextureOrientation.HORIZONTAL, 3, 4),
        _GABLE,
        (
            OpeningShape.SEGMENTAL,
            OpeningShape.RECTANGULAR,
        ),
        OpeningShape.SEGMENTAL,
        _Opening(
            DoorKind.MAIN_ENTRANCE,
            TrimKind.BRICK_SURROUND,
            ShutterKind.NONE,
            PedimentKind.KEYSTONE_LINTEL,
        ),
        False,
        _CLASSICAL,
        ColumnKind.CLASSICAL_ORDER,
        RailingKind.WROUGHT_IRON,
        _CHIMNEY,
    ),
    16: _Recipe(
        _palette(
            (MaterialKind.BRICK, _RUSSET),
            (MaterialKind.NATURAL_STONE, _SAND),
            (MaterialKind.TIMBER_CLADDING, _WHITE),
        ),
        _DARK_SLATE,
        _LIGHT_STONE,
        _Joinery(_WHITE, _WHITE, _FOREST),
        _texture(0.08, TextureOrientation.HORIZONTAL, 3, 4),
        _PITCHED,
        _RECT,
        OpeningShape.RECTANGULAR,
        _Opening(
            DoorKind.DOUBLE_PORTAL,
            TrimKind.WIDE_MOLDED,
            ShutterKind.PANELED,
            PedimentKind.TRIANGULAR,
        ),
        False,
        _CLASSICAL,
        ColumnKind.CLASSICAL_ORDER,
        RailingKind.WOOD_BALUSTERS,
        _CHIMNEY,
    ),
    17: _Recipe(
        _palette(
            (MaterialKind.TIMBER_CLADDING, _WALNUT),
            (MaterialKind.TIMBER_CLADDING, _CEDAR),
            (MaterialKind.TIMBER_CLADDING, _RUSSET),
        ),
        _DARK_SLATE,
        _STONE,
        _Joinery(_RUSSET, _RUSSET, _RUSSET),
        _texture(0.13, TextureOrientation.HORIZONTAL, 3, 4),
        _GABLE,
        _RECT,
        OpeningShape.RECTANGULAR,
        _CASED,
        False,
        (DecorElementKind.EAVE_CORNICE,),
        ColumnKind.SQUARE_TIMBER,
        RailingKind.WOOD_BALUSTERS,
        _CHIMNEY,
    ),
    18: _Recipe(
        _palette(
            (MaterialKind.TIMBER_CLADDING, _WHITE), _STONE, (MaterialKind.TIMBER_CLADDING, _SLATE)
        ),
        _SEAM,
        _STONE,
        _Joinery(_WHITE, _CREAM, _SLATE),
        _texture(0.16, TextureOrientation.HORIZONTAL, 2, 3),
        _GABLE,
        _RECT,
        OpeningShape.RECTANGULAR,
        _HOODED,
        False,
        _BOARDS,
        ColumnKind.SQUARE_TIMBER,
        RailingKind.WOOD_BALUSTERS,
        _CHIMNEY,
    ),
    19: _Recipe(
        _palette(_BRICK, (MaterialKind.TIMBER_CLADDING, _SAGE), _BOARD),
        _DARK_SLATE,
        _BRICK,
        _Joinery(_WALNUT, _CREAM, _SAGE),
        _texture(0.19, TextureOrientation.HORIZONTAL, 3, 1),
        _PITCHED,
        _RECT,
        OpeningShape.RECTANGULAR,
        _CASED,
        True,
        (
            DecorElementKind.GABLE_BARGEBOARD,
            DecorElementKind.CORNER_BOARD,
        ),
        ColumnKind.TAPERED_PIER,
        RailingKind.WOOD_BALUSTERS,
        _CHIMNEY,
    ),
    20: _Recipe(
        _palette((MaterialKind.BRICK, _CEDAR), _LIGHT_STONE, _DARK_BOARD),
        _TILE,
        _LIGHT_STONE,
        _Joinery(_WALNUT, _LIMESTONE, _WALNUT),
        _texture(0.065, TextureOrientation.HORIZONTAL, 4, 1),
        _HIP,
        _RECT,
        OpeningShape.RECTANGULAR,
        _PLAIN,
        False,
        _HORIZONTAL,
        ColumnKind.TAPERED_PIER,
        RailingKind.SOLID_PARAPET,
        _CHIMNEY,
    ),
    21: _Recipe(
        _palette(
            (MaterialKind.STUCCO, _WHITE),
            (MaterialKind.NATURAL_STONE, _SAND),
            (MaterialKind.CERAMIC_TILE, _SEA),
        ),
        _TILE,
        _LIGHT_STONE,
        _Joinery(_WALNUT, _SEA, _SEA),
        _texture(0.3, TextureOrientation.GRID, 2, 2),
        _HIP,
        (
            OpeningShape.ARCHED,
            OpeningShape.RECTANGULAR,
        ),
        OpeningShape.ARCHED,
        _Opening(
            DoorKind.DOUBLE_PORTAL, TrimKind.STONE_ARCHITRAVE, ShutterKind.NONE, PedimentKind.NONE
        ),
        False,
        (DecorElementKind.EAVE_CORNICE,),
        ColumnKind.TAPERED_PIER,
        RailingKind.WROUGHT_IRON,
        _CHIMNEY,
    ),
    22: _Recipe(
        _palette(
            (MaterialKind.NATURAL_STONE, _SAND),
            (MaterialKind.LIME_WASH, _CREAM),
            (MaterialKind.TIMBER_CLADDING, _SAGE),
        ),
        _TILE,
        _STONE,
        _Joinery(_CREAM, _LIMESTONE, _SAGE),
        _texture(0.27, TextureOrientation.HORIZONTAL, 2, 3),
        _PITCHED,
        _RECT,
        OpeningShape.RECTANGULAR,
        _Opening(
            DoorKind.MAIN_ENTRANCE,
            TrimKind.STONE_ARCHITRAVE,
            ShutterKind.LOUVERED,
            PedimentKind.KEYSTONE_LINTEL,
        ),
        False,
        (
            DecorElementKind.EAVE_CORNICE,
            DecorElementKind.QUOIN_RUST,
        ),
        ColumnKind.SQUARE_TIMBER,
        RailingKind.WROUGHT_IRON,
        _CHIMNEY,
    ),
    23: _Recipe(
        _palette((MaterialKind.PLASTER, _CREAM), _LIGHT_STONE, (MaterialKind.STUCCO, _SAND)),
        _TILE,
        _LIGHT_STONE,
        _Joinery(_WALNUT, _LIMESTONE, _FOREST),
        _texture(0.5, TextureOrientation.HORIZONTAL, 2, 3),
        _HIP,
        _RECT,
        OpeningShape.RECTANGULAR,
        _Opening(
            DoorKind.DOUBLE_PORTAL,
            TrimKind.STONE_ARCHITRAVE,
            ShutterKind.NONE,
            PedimentKind.TRIANGULAR,
        ),
        False,
        (
            DecorElementKind.EAVE_CORNICE,
            DecorElementKind.BELT_COURSE,
        ),
        ColumnKind.CLASSICAL_ORDER,
        RailingKind.SOLID_PARAPET,
        _CHIMNEY,
    ),
    24: _Recipe(
        _palette(_BRICK, (MaterialKind.CERAMIC_TILE, _FOREST), (MaterialKind.CERAMIC_TILE, _WHITE)),
        (MaterialKind.CERAMIC_TILE, _SAND),
        _STONE,
        _Joinery(_WALNUT, _WHITE, _FOREST),
        _texture(0.14, TextureOrientation.GRID, 2, 2),
        (
            RoofKind.FLAT,
            RoofKind.HIP,
        ),
        (
            OpeningShape.RECTANGULAR,
            OpeningShape.ARCHED,
        ),
        OpeningShape.ARCHED,
        _Opening(
            DoorKind.DOUBLE_PORTAL, TrimKind.BRICK_SURROUND, ShutterKind.LOUVERED, PedimentKind.NONE
        ),
        False,
        (
            DecorElementKind.BELT_COURSE,
            DecorElementKind.FRIEZE_PANEL,
        ),
        ColumnKind.SQUARE_TIMBER,
        RailingKind.WROUGHT_IRON,
        _CHIMNEY,
    ),
}


@cache
def all_style_rules() -> tuple[StyleArchitecturalRule, ...]:
    """Все правила в порядке идентификаторов профилей."""
    return tuple(_rule(i, _RECIPES[i]) for i in range(1, 25))


def get_style_rule(profile_id: int) -> StyleArchitecturalRule:
    """Выбрать правило по номеру профиля."""
    if type(profile_id) is not int or profile_id not in _RECIPES:
        raise ValueError(f"Неизвестный профиль стиля {profile_id}")
    return all_style_rules()[profile_id - 1]
