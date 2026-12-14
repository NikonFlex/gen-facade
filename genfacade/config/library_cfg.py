from typing import Self

from pydantic import Field, model_validator

from genfacade.config.base import Section
from genfacade.schema import (
    ElementClass,
)


class Fill(Section):
    wall: str
    glass: str
    other: str


class Course(Section):
    """Ряд рисунка материала: высота и места вертикальных швов внутри периода рисунка."""

    h_m: float
    joints_m: list[float]


class Hatch(Section):
    """Рисунок вида материала на листе (SVG `<pattern>` в метрах фасада): ряды снизу вверх,
    повторяются по высоте и по ширине `width_m`. vertical — рисунок повёрнут: ряды стоят
    вертикально (доска с планкой, фальц), швы идут поперёк них."""

    vertical: bool
    line_m: float     # толщина линии шва
    groove_m: float   # вторая линия рядом с каждым швом — нахлёст обшивки, планка; 0 — нет
    width_m: float    # период по ряду; без швов в ряду — любой
    courses: list[Course]


class PbrSurface(Section):
    roughness: float = Field(ge=0, le=1)
    metalness: float = Field(ge=0, le=1)
    bump: float = Field(ge=0)
    normal: float = Field(ge=0)
    rough: float = Field(ge=0)
    tile_m: float = Field(gt=0)
    tile_w_m: float = Field(gt=0)
    tile_h_m: float = Field(gt=0)
    smooth: bool


class Library(Section):
    grain: dict[str, str]
    surface: dict[str, PbrSurface]
    kinds: dict[str, str]
    # Вид → вид, под которым его видит модель шага 4 (gf#317): словарь модели — виды, которыми она
    # обучена; новый вид добавляется записью здесь и переобучения не требует
    model_kinds: dict[str, str] = {}
    patterns: dict[str, Hatch]  # вид → рисунок; вида нет — зона и элемент сплошным цветом
    pattern_darken: float       # линии рисунка: каждый канал цвета материала × (1 − это)
    unhatched_cls: list[ElementClass]  # элементы этих классов рисуют себя сами
    fill: Fill
    class_fill: dict[ElementClass, str]  # опечатка в классе элемента — ошибка загрузки

    def pbr(self) -> dict:
        return self.model_dump(include={"grain", "surface"})

    @model_validator(mode="after")
    def _complete_grain(self) -> Self:
        if mismatch := self.kinds.keys() ^ self.grain.keys():
            raise ValueError(f"grain: расхождение с kinds — {sorted(mismatch)}")
        if missing := (set(self.grain.values()) | {"plaster"}) - self.surface.keys():
            raise ValueError(f"grain: нет параметров surface — {sorted(missing)}")
        return self

    @model_validator(mode="after")
    def _kinds_are_consistent(self) -> Self:
        unknown = self.patterns.keys() - self.kinds.keys()
        if unknown:
            raise ValueError(f"рисунок у вида, которого нет в [kinds]: {sorted(unknown)}")
        bad = {k: v for k, v in self.model_kinds.items()
               if k not in self.kinds or v not in self.kinds or v in self.model_kinds}
        if bad:
            raise ValueError(f"model_kinds: вид и его образ должны быть в [kinds], а образ — "
                             f"не сам заменяемый: {sorted(bad.items())}")
        return self

    def model_kind(self, kind: str) -> str:
        """Вид материала в условии модели шага 4."""
        return self.model_kinds.get(kind, kind)
