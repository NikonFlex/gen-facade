"""Public data contract. Local coordinates, left and bottom edges, positive y upwards."""

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from itertools import pairwise
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

Name = Annotated[str, Field(min_length=1)]
Positive = Annotated[float, Field(gt=0)]
Floor = Annotated[int, Field(gt=0)]
Polygon = Annotated[list[tuple[float, float]], Field(min_length=3)]
Unit = Annotated[str, Field(pattern="^(m|relative)$")]
Color = Annotated[str, Field(pattern="^#[0-9a-fA-F]{6}$")]


class Record(BaseModel):
    model_config = ConfigDict(
        extra="forbid", allow_inf_nan=False, frozen=True, str_strip_whitespace=True
    )


class Element(Record):
    id: Name
    type: Name
    x: float
    y: float
    width: Positive
    height: Positive
    floor: Floor | None = None
    parent: Name | None = None
    material: Name | None = None
    color: Color | None = None
    variant: Name | None = None
    outline: Polygon | None = None


class Zone(Record):
    role: Name
    material: Name
    polygon: Polygon
    color: Color | None = None


def _unique(values: list[str], name: str):
    if len(set(values)) != len(values):
        raise ValueError(f"Повторяются {name}")


class Wall(Record):
    id: Name
    width: Positive
    height: Positive
    elements: list[Element] | None = None
    outline: Polygon | None = None
    outline_complete: bool = True
    zones: list[Zone] | None = None
    role: Name | None = None
    known: list[Name] | None = None

    @model_validator(mode="after")
    def unique(self) -> Self:
        _unique([e.id for e in self.elements or []], "ID элементов стены")
        return self

    def observes(self, kind: str) -> bool:
        return self.elements is not None and (
            self.known is None or kind in self.known or any(e.type == kind for e in self.elements)
        )


class House(Record):
    closed: bool = False
    id: Name = "house"
    walls: list[Wall] = Field(min_length=1)
    unit: Unit = "m"
    floors: Floor | None = None
    roof: Name | None = None
    roof_material: Name | None = None
    roof_color: Color | None = None
    pitch: float | None = None
    style: Name | None = None
    terrace: bool | None = None
    plinth: float | None = Field(default=None, ge=0)
    decor: Name | None = None
    palette: dict[Name, Color] = Field(default_factory=dict)

    @model_validator(mode="after")
    def unique(self) -> Self:
        _unique([w.id for w in self.walls], "ID стен")
        return self


class Opening(Record):
    wall: Name
    type: Name
    x: float
    width: Positive
    floor: Floor = 1


class Task(Record):
    window_floors: list[Floor] = Field(default_factory=list)
    floor_edges: list[float] = Field(default_factory=list)
    min_windows: int | None = Field(default=None, ge=0)
    min_doors: int | None = Field(default=None, ge=0)
    floors: Floor | None = None
    roof: Name | None = None
    style: Name | None = None
    terrace: bool | None = None
    decor: Name | None = None
    plinth: bool | None = None
    materials: list[Name] = Field(default_factory=list)
    required: list[Name] = Field(default_factory=list)
    forbidden: list[Name] = Field(default_factory=list)
    openings: list[Opening] = Field(default_factory=list)
    sides: list[Name] = Field(default_factory=list)
    unit: Unit = "m"

    @model_validator(mode="after")
    def consistent(self) -> Self:
        _unique(self.sides, "ID сторон задания")
        if len(set(self.window_floors)) != len(self.window_floors):
            raise ValueError("Повторяются этажи задания")
        levels = self.floors
        if self.floor_edges:
            if len(self.floor_edges) < 2 or any(a >= b for a, b in pairwise(self.floor_edges)):
                raise ValueError("Нужны строго возрастающие отметки этажей от пола до карниза")
            if levels and levels + 1 != len(self.floor_edges):
                raise ValueError("Число отметок не совпадает с этажностью")
            levels = len(self.floor_edges) - 1
        if levels and max(self.window_floors, default=0) > levels:
            raise ValueError("Запрошенный этаж выше заданной этажности")
        if self.window_floors and "window" in self.forbidden:
            raise ValueError("Нельзя требовать и запрещать окна одновременно")
        if set(self.required) & set(self.forbidden):
            raise ValueError("Один элемент одновременно обязателен и запрещён")
        return self


@dataclass(frozen=True)
class Context:
    house: House
    task: Task
    slope_windows: bool = True


class Status(StrEnum):
    PASS = "PASS"  # noqa: S105 — статус проверки
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    INFO = "INFO"


@dataclass(frozen=True)
class Issue:
    message: str
    wall: str | None = None
    elements: tuple[str, ...] = ()


@dataclass(frozen=True)
class Outcome:
    status: Status
    value: float | int | str | None = None
    issues: tuple[Issue, ...] = ()


@dataclass(frozen=True)
class Check:
    id: str
    group: str
    title: str
    unit: str
    compute: Callable[[Context], Outcome]
    hard: bool = False
    version: str = "1"
