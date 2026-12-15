"""Поведение моделей шага 1, которое не выражается в JSON Schema."""

from enum import StrEnum

from pydantic import Field

from genfacade.schema import LayoutHints, Model


class FrozenModel(Model, frozen=True):
    """Все ответы валидируются при создании, правки используют model_copy."""


class PatchBase(LayoutHints, frozen=True):
    def is_empty(self) -> bool:
        return not self.model_dump(exclude_none=True, exclude_defaults=True)


class ActionKind(StrEnum):
    DARKEN = "darken"
    LIGHTEN = "lighten"
    COPY = "copy_color"
    RESTORE = "restore_material"
    ON = "shutters_on"
    OFF = "shutters_off"
    PAINT = "paint"
    WIDER = "wider"
    NARROWER = "narrower"
    TALLER = "taller"
    SHORTER = "shorter"
    LEFT = "move_left"
    RIGHT = "move_right"


class Target(StrEnum):
    MAIN = "main"
    PLINTH = "plinth"
    TRIM = "trim"
    ACCENT = "accent"
    ROOF = "roof"
    DOOR = "door"
    WINDOW = "window"
    SHUTTER = "shutter"


class Action(FrozenModel):
    op: ActionKind
    target: Target
    source: Target | None = None
    side: str | None = Field(None, pattern="^[NSEW]$")
    floor: int | None = Field(None, ge=1, le=3)
    number: int | None = Field(None, ge=1, le=100)
    color: str | None = Field(None, pattern="^#[0-9a-fA-F]{6}$")
    amount_cm: int | None = Field(None, ge=1, le=100)


class ResponseBase(FrozenModel):
    action: Action | None = None

    # Служебный признак вызова не входит в JSON обучающих ответов.
    _fallback: bool = False
    _windows: set[tuple[int, str]] = set()

    @property
    def fallback(self) -> bool:
        return self._fallback
