"""Распределение комнат по внешним стенам и оси садовых выходов."""

from lume.contracts import (
    DoorKind,
    PlanIR,
    PlanOpening,
    RoofKind,
    RoomGraph,
    RoomNode,
    RoomRole,
    YardLayout,
    YardPlacementSide,
)
from lume.contracts.detailing import CORNER_MARGIN_M
from lume.contracts.style_palettes import StyleArchitecturalRule
from lume.data.garden import outlets
from lume.data.records import Recipe
from lume.geometry.terrain import WallAxis


def _opening(
    axis: WallAxis, name: str, center: float, size: tuple[float, float, float]
) -> PlanOpening:
    width, sill, height = size
    offset = round(center - width / 2, 3)
    # Та же пара операций, что при декодировании по оси слота.
    return PlanOpening(
        opening_id=name,
        wall_id=axis.wall.wall_id,
        offset_m=(offset + width / 2) - width / 2,
        width_m=width,
        height_m=height,
        sill_m=sill,
        is_main_entrance=name == "entry",
    )


def _side_windows(axis: WallAxis, recipe: Recipe) -> list[PlanOpening]:
    name = axis.wall.wall_id
    items = [
        _opening(axis, f"{name}-bath", 2, (0.75, 1.5, 0.75)),
        _opening(axis, f"{name}-living", axis.length - 2, (2, 0.3, 2.1)),
    ]
    if recipe.has_attic and recipe.roof not in (RoofKind.HIP, RoofKind.FLAT):
        items.append(
            _opening(axis, f"{name}-attic", axis.length / 2, (1, 3 * recipe.full_storeys + 0.45, 1))
        )
    return items


def fenestration(plan: PlanIR, recipe: Recipe, rule: StyleArchitecturalRule) -> PlanIR:
    front = WallAxis.along(plan.walls[0])
    width = 1.6 if rule.main_door_kind is DoorKind.DOUBLE_PORTAL else 1.1
    items = [
        _opening(front, "entry", 7, (width, 0, 2.2)),
        _opening(front, "utility", 2, (0.8, 1.4, 0.8)),
        _opening(front, "kitchen", 11, (1.6, 0.9, 1.4)),
    ]
    levels = {w.wing_id: w.full_storeys for w in plan.wings}
    for side, axis in outlets(plan).items():
        if side is YardPlacementSide.REAR:
            width = min(2, (axis.length - 2) / 2 - CORNER_MARGIN_M)
            for i, c in enumerate(
                (axis.length / 2 - 1 - width / 2, axis.length / 2 + 1 + width / 2)
            ):
                items.append(_opening(axis, f"garden-{i}", c, (width, 0.25, 2.1)))
        else:
            items.extend(_side_windows(axis, recipe))
    for wall in plan.walls:
        axis = WallAxis.along(wall)
        if levels[wall.wing_id] == 2 and axis.length >= 4:
            for i, c in enumerate((axis.length * 0.28, axis.length * 0.72)):
                items.append(_opening(axis, f"bed-{wall.wall_id}-{i}", c, (1.25, 3.85, 1.45)))
    return plan.model_copy(update={"openings": tuple(items)})


def doors(
    plan: PlanIR, yard: YardLayout, rule: StyleArchitecturalRule, seed: int
) -> tuple[PlanIR, dict[str, DoorKind]]:
    axes = outlets(plan)
    side = next(c.placement_side for c in yard.candidates if c.option_id == yard.chosen_option_id)
    axis = axes[side]
    items = [*plan.openings, _opening(axis, "terrace", round(axis.length / 2, 2), (1.6, 0, 2.2))]
    kinds = {"entry": rule.main_door_kind, "terrace": DoorKind.TERRACE_GLASS}
    if seed % 3 == 0:
        other = axes[
            YardPlacementSide.SIDE_RIGHT
            if side is YardPlacementSide.SIDE_LEFT
            else YardPlacementSide.SIDE_LEFT
        ]
        items.append(_opening(other, "service", other.length / 2, (1, 0, 2.1)))
        kinds["service"] = DoorKind.SERVICE_SIDE
    if seed % 4 == 0:
        items.append(_opening(WallAxis.along(plan.walls[0]), "garage", 4.35, (2.9, 0, 2.4)))
        kinds["garage"] = DoorKind.GARAGE_GATE
    ordered = sorted(items, key=lambda o: (o.wall_id, o.opening_id))
    return plan.model_copy(update={"openings": tuple(ordered)}), kinds


def room_graph(plan: PlanIR, recipe: Recipe) -> RoomGraph:
    front = plan.walls[0].wall_id
    sides = (plan.walls[1].wall_id, plan.walls[-1].wall_id)
    garden = outlets(plan)[YardPlacementSide.REAR].wall.wall_id
    rooms = []
    edges = []
    hubs = {}

    def add(role: RoomRole, walls: tuple[str, ...], level: int = 1, attic: bool = False) -> None:
        node = _room(role, walls, level, attic)
        rooms.append(node)
        if role is RoomRole.CORRIDOR:
            hubs[level] = node.room_id
            if level > 1:
                edges.append((hubs[level - 1], node.room_id))
        else:
            edges.append((hubs[level], node.room_id))

    add(RoomRole.CORRIDOR, (front,))
    add(RoomRole.LIVING, (*sides, garden))
    add(RoomRole.KITCHEN, (front, sides[0]))
    add(RoomRole.UTILITY, (front, sides[1]))
    add(RoomRole.BATHROOM, sides)
    if recipe.full_storeys == 2:
        add(RoomRole.CORRIDOR, (front,), 2)
        add(RoomRole.BATHROOM, (front,), 2)
    add(RoomRole.BEDROOM, sides, recipe.full_storeys)
    if recipe.has_attic:
        add(RoomRole.BEDROOM, sides, recipe.full_storeys, True)
    return RoomGraph(rooms=tuple(rooms), adjacencies=tuple(edges))


def _room(role: RoomRole, walls: tuple[str, ...], level: int, attic: bool) -> RoomNode:
    return RoomNode(
        room_id=f"{role}-{level}-{int(attic)}",
        role=role,
        wall_ids=walls,
        storey_index=level,
        in_attic=attic,
        privacy_budget=int(role in (RoomRole.LIVING, RoomRole.KITCHEN)),
    )
