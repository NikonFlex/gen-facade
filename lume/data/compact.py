"""Малый прямоугольник. Окно и примыкание комнаты к стене задаются вместе."""

from dataclasses import dataclass, field

from pydantic import BaseModel, Field

from lume.contracts import (
    DoorKind,
    PlanIR,
    PlanMode,
    PlanOpening,
    RoofKind,
    RoomGraph,
    RoomNode,
    RoomRole,
)
from lume.contracts.base import FROZEN_CONFIG
from lume.contracts.detailing import CORNER_MARGIN_M, TrimKind
from lume.contracts.style_palettes import StyleArchitecturalRule, get_style_rule
from lume.data.records import Recipe
from lume.data.rooms import _center, _opening, _room
from lume.geometry.terrain import WallAxis


class CompactSize(BaseModel):
    model_config = FROZEN_CONFIG

    width_m: float = Field(ge=5, le=16, multiple_of=0.1)
    depth_m: float = Field(ge=5, le=14, multiple_of=0.1)
    paired_bedrooms: bool = False


@dataclass
class _Layout:
    plan: PlanIR
    mirrored: bool
    rule: StyleArchitecturalRule
    paired: bool
    rooms: list[RoomNode] = field(default_factory=list)
    links: list[tuple[str, str]] = field(default_factory=list)
    openings: list[PlanOpening] = field(default_factory=list)

    def axis(self, index: int) -> WallAxis:
        return WallAxis.along(self.plan.walls[index])

    def add(self, node: RoomNode, parent: RoomNode | None, *windows: PlanOpening) -> RoomNode:
        self.rooms.append(node)
        if parent:
            self.links.append((parent.room_id, node.room_id))
        self.openings.extend(windows)
        return node

    def lower_axis(self, axis: WallAxis, target: float, width: float) -> float:
        centers = [
            _center(o)
            for o in self.openings
            if o.wall_id == axis.wall.wall_id and 0 < o.sill_m < self.pitch
        ]
        best = min(centers, key=lambda x: abs(x - target))
        margin = CORNER_MARGIN_M + width / 2
        return min(axis.length - margin, max(margin, best))

    @property
    def pitch(self) -> float:
        main = self.plan.wings[0]
        return main.eave_height_m / main.full_storeys

    @property
    def panoramic(self) -> bool:
        return self.rule.trim_kind is TrimKind.NONE


def _entry(layout: _Layout) -> RoomNode:
    front = layout.axis(0)
    portal = layout.rule.main_door_kind is DoorKind.DOUBLE_PORTAL
    center = front.length / 2
    sign = -1 if layout.mirrored else 1
    entry = center if portal or layout.paired else center - sign * min(1.2, center / 3)
    door = _opening(front, "entry", entry, (1.6 if portal else 1.1, 0, 2.2))
    hall = _room(RoomRole.CORRIDOR, (front.wall.wall_id,), 1, False)
    layout.add(hall, None, door)
    _kitchen(layout, hall, entry, sign)
    if front.length >= 7.5:
        utility_at = center - sign * (center - 1.1)
        utility = _opening(front, "utility", utility_at, (0.9, 1.35, 0.95))
        layout.add(_room(RoomRole.UTILITY, hall.wall_ids, 1, False), hall, utility)
    elif layout.paired:
        at = center - sign * (center / 2 + 0.45)
        layout.openings.append(_opening(front, "hall", at, (1.25, 0.95, 1.35)))
    return hall


def _kitchen(layout: _Layout, hall: RoomNode, entry: float, sign: int) -> None:
    front = layout.axis(0)
    center = front.length / 2
    portal = layout.rule.main_door_kind is DoorKind.DOUBLE_PORTAL
    # При центральном портале оставляем свободными обе опоры крыльца.
    span = center + abs(entry - center)
    count = 2 if span >= 6 else 1
    clearance = 1.3 if portal else 1.1
    step = (span - clearance - 0.4) / count
    width = min(1.8 if layout.panoramic else 1.25, step - (0.2 if count == 2 else 0))
    windows = [
        _opening(
            front,
            "kitchen" if i == 0 else "kitchen-2",
            entry + sign * (clearance + step * (i + 0.5)),
            (width, 0.95, 1.35),
        )
        for i in range(count)
    ]
    layout.add(_room(RoomRole.KITCHEN, hall.wall_ids, 1, False), hall, *windows)


def _living(layout: _Layout, hall: RoomNode) -> RoomNode:
    rear = layout.axis(2)
    # Выход на террасу может оказаться на любой из трёх стен.
    # Оставляем по центру 2 м до того, как двор выберет сторону.
    band = (rear.length - 2) / 2
    width = min(2.2 if layout.panoramic else 1.45, band - 0.4)
    size = (width, 0.35, 1.95)
    centers = (band - width / 2, rear.length - band + width / 2)
    living = _room(RoomRole.LIVING, (rear.wall.wall_id,), 1, False)
    return layout.add(
        living,
        hall,
        _opening(rear, "living", centers[0], size),
        _opening(rear, "dining", centers[1], size),
    )


def _private(layout: _Layout, hall: RoomNode, living: RoomNode, recipe: Recipe) -> None:
    bath = layout.axis(1 if layout.mirrored else 3)
    quiet = layout.axis(3 if layout.mirrored else 1)
    # Торцы ориентированы встречно. Санузел у входа, спальня у сада.
    bath_at = 1 if bath.dy > 0 else bath.length - 1
    bath_window = _opening(bath, "bathroom", bath_at, (0.8, 1.5, 0.8))
    layout.add(_room(RoomRole.BATHROOM, (bath.wall.wall_id,), 1, False), hall, bath_window)
    if recipe.full_storeys == 2:
        front = layout.axis(0)
        entrance = next(o for o in layout.openings if o.is_main_entrance)
        light = _opening(front, "stairs", _center(entrance), (1, layout.pitch + 1, 1.25))
        hall = layout.add(_room(RoomRole.CORRIDOR, hall.wall_ids, 2, False), hall, light)
        if layout.paired:
            _street_bedroom(layout, hall, bath)
    level = recipe.full_storeys
    sill = layout.pitch * (level - 1) + 0.85
    width = min(1.45, quiet.length / 2 - 1.5)
    setback = 0.45 + width / 2
    at = quiet.length - setback if quiet.dy > 0 else setback
    window = _opening(quiet, "bedroom", at, (width, sill, 1.45))
    if level == 2:
        rear = layout.axis(2)
        bedroom = _room(RoomRole.BEDROOM, (quiet.wall.wall_id, rear.wall.wall_id), level, False)
        # Садовая стена направлена с востока на запад. Берём ось у торца спальни.
        target = 0 if quiet.dy > 0 else rear.length
        center = layout.lower_axis(rear, target, 1.55)
        view = _opening(rear, "bedroom-garden", center, (1.55, sill, 1.45))
        layout.add(bedroom, hall, window, view)
    else:
        bedroom = _room(RoomRole.BEDROOM, (quiet.wall.wall_id,), level, False)
        layout.add(bedroom, living if layout.mirrored else hall, window)
    if recipe.has_attic:
        _attic(layout, hall, recipe)


def _street_bedroom(layout: _Layout, hall: RoomNode, side: WallAxis) -> None:
    front = layout.axis(0)
    walls = (side.wall.wall_id, front.wall.wall_id)
    room = _room(RoomRole.BEDROOM, walls, 2, False)
    room = room.model_copy(update={"room_id": room.room_id + "-street"})
    size = (1.25, layout.pitch + 0.85, 1.45)
    at = layout.lower_axis(side, 0 if side.dy > 0 else side.length, size[0])
    x = layout.lower_axis(front, front.length if side.dy > 0 else 0, size[0])
    layout.add(
        room,
        hall,
        _opening(side, "bedroom-side", at, size),
        _opening(front, "bedroom-street", x, size),
    )


def _attic(layout: _Layout, hall: RoomNode, recipe: Recipe) -> None:
    sides = (layout.axis(1), layout.axis(3))
    fraction = 0.77 if recipe.roof is RoofKind.SHED else 0.5
    sill = layout.plan.wings[0].eave_height_m + 0.45
    windows = [
        _opening(side, f"{side.wall.wall_id}-attic", side.length * x, (1, sill, 1))
        for side, x in zip(sides, (fraction, 1 - fraction), strict=True)
    ]
    walls = tuple(side.wall.wall_id for side in sides)
    layout.add(_room(RoomRole.BEDROOM, walls, recipe.full_storeys, True), hall, *windows)


def compact_windows(
    plan: PlanIR, recipe: Recipe, size: CompactSize, draw: float
) -> tuple[PlanIR, RoomGraph]:
    if plan.openings or plan.mode is not PlanMode.BLANK_CUBE:
        raise ValueError("Разметка допустима только на пустой оболочке")
    layout = _Layout(
        plan, draw < 0.5, get_style_rule(recipe.style_profile_id), size.paired_bedrooms
    )
    hall = _entry(layout)
    living = _living(layout, hall)
    _private(layout, hall, living, recipe)
    base = plan.model_copy(
        update={"mode": PlanMode.WITH_OPENINGS, "openings": tuple(layout.openings)}
    )
    return base, RoomGraph(rooms=tuple(layout.rooms), adjacencies=tuple(layout.links))
