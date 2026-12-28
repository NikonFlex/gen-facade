"""Распределение комнат по внешним стенам и оси садовых выходов."""

from itertools import pairwise

from lume.contracts import (
    DoorKind,
    PlanIR,
    PlanMode,
    PlanOpening,
    RoofKind,
    RoomGraph,
    RoomNode,
    RoomRole,
    YardLayout,
    YardPlacementSide,
)
from lume.contracts.detailing import CORNER_MARGIN_M, ColumnKind, TrimKind
from lume.contracts.style_palettes import StyleArchitecturalRule
from lume.data.garden import outlets
from lume.data.records import Recipe
from lume.geometry.terrain import WallAxis

ATTIC_WINDOW_ROOFS = frozenset((RoofKind.GABLE, RoofKind.SHED, RoofKind.HALF_HIP, RoofKind.MANSARD))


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


def _center(opening: PlanOpening) -> float:
    return opening.offset_m + opening.width_m / 2


def _aligned_centers(axis: WallAxis, count: int, width: float, lower: list[float]):
    # У каждого окна свой пролёт. Сохраняем место для соседней рамы
    # даже при встречных сдвигах к нижним проёмам.
    step = axis.length / count
    edge = width / 2 + CORNER_MARGIN_M
    gap = width + CORNER_MARGIN_M
    left = edge
    for i in range(count):
        middle = step * (i + 0.5)
        right = min(axis.length - edge, middle + step - gap)
        anchors = [x for x in lower if i * step <= x < (i + 1) * step]
        target = min(anchors, key=lambda x: abs(x - middle)) if anchors else middle
        center = min(right, max(left, target))
        yield center
        left = center + gap


def _upper_row(
    axis: WallAxis, pitch: float, panoramic: bool, items: list[PlanOpening]
) -> list[PlanOpening]:
    name = axis.wall.wall_id
    lower = [_center(o) for o in items if o.wall_id == name and o.sill_m < pitch]
    count = max(2, round(axis.length / (4.5 if panoramic else 3.2)))
    width = min(1.8 if panoramic else 1.2, axis.length / count - 0.8)
    if any(o.wall_id == name and o.is_main_entrance for o in items):
        # Вход и ворота тоже задают пролёт. При тесном простенке сужаем
        # весь верхний ряд одинаково, не сдвигая его крайние окна.
        centers = sorted(lower)
        margin = min(centers[0], axis.length - centers[-1]) - CORNER_MARGIN_M
        step = min(b - a for a, b in pairwise(centers))
        width = int(round(500 * min(width, 2 * margin, step - CORNER_MARGIN_M), 6)) / 500
    else:
        centers = _aligned_centers(axis, count, width, lower)
    return [
        _opening(axis, f"bed-{name}-{i}", c, (width, pitch + 0.85, 1.45))
        for i, c in enumerate(centers)
    ]


def _living_size(panoramic: bool) -> tuple[float, float, float]:
    return (2.35, 0.25, 2.15) if panoramic else (1.55, 0.45, 1.9)


def _side_windows(
    axis: WallAxis, recipe: Recipe, eave: float, panoramic: bool
) -> list[PlanOpening]:
    name = axis.wall.wall_id
    setback = round(axis.length / 4, 2)
    bath = (0.9, 1.4, 0.9) if panoramic else (0.75, 1.5, 0.75)
    living = _living_size(panoramic)
    items = [
        _opening(axis, f"{name}-bath", setback, bath),
        _opening(axis, f"{name}-living", axis.length - setback, living),
    ]
    if recipe.has_attic and recipe.roof in ATTIC_WINDOW_ROOFS:
        # На односкатной кровле обе оси ближе к высокой северной стене.
        fraction = 0.77 if recipe.roof is RoofKind.SHED else 0.5
        center = axis.length * (fraction if axis.dy > 0 else 1 - fraction)
        items.append(_opening(axis, f"{name}-attic", center, (1, eave + 0.45, 1)))
    return items


def _street(
    front: WallAxis, rule: StyleArchitecturalRule, draw: float, garage: bool
) -> tuple[list[PlanOpening], bool]:
    if garage:
        return _garage_street(front, rule, draw)
    portal = rule.main_door_kind is DoorKind.DOUBLE_PORTAL
    panoramic = rule.trim_kind is TrimKind.NONE
    # Американский колониальный профиль сохраняет ось и с деревянными стойками.
    axial = portal or rule.porch_column_kind is ColumnKind.CLASSICAL_ORDER or rule.profile_id == 17
    shift = 0 if axial else int(3 * draw) - 1
    minimum = 2.9 if panoramic else 2.5
    if shift and front.length >= 4 * minimum:
        count, entrance = 4, (1 if shift < 0 else 2)
    else:
        count = 5 if front.length >= 5 * minimum else 3
        entrance = count // 2
    # Чётный шаг в миллиметрах оставляет парные оси на сетке при любом числе пролётов.
    step = round(500 * front.length / count) / 500
    centers = [front.length / 2 + (i - (count - 1) / 2) * step for i in range(count)]
    window = (min(2.1, step - 0.8), 0.9, 1.5) if panoramic else (1.25, 0.9, 1.45)
    door = (1.6 if portal else 1.1, 0, 2.2)
    items = [_opening(front, "entry", centers[entrance], door)]
    names = ["street-living", "utility", "entry", "kitchen", "kitchen-2"]
    for i, center in enumerate(centers):
        if i != entrance:
            items.append(_opening(front, names[2 + i - entrance], center, window))
    return items, entrance == 2


def _garage_street(
    front: WallAxis, rule: StyleArchitecturalRule, draw: float
) -> tuple[list[PlanOpening], bool]:
    portal = rule.main_door_kind is DoorKind.DOUBLE_PORTAL
    panoramic = rule.trim_kind is TrimKind.NONE
    center = front.length / 2
    displacement = min(2, (front.length - 7) / 2)
    entry = center if portal else center + (int(3 * draw) - 1) * displacement
    # Оставить слева место под техническое окно и ворота по оси проезда.
    entry = max(6.5, entry)
    items = [_opening(front, "entry", entry, (1.6 if portal else 1.1, 0, 2.2))]
    left = entry - 4.2
    utility = (1, 1.3, 1) if panoramic else (0.8, 1.4, 0.8)
    street_view = left >= 5
    if street_view:
        living = _living_size(panoramic)
        items.append(_opening(front, "street-living", left * 0.32, living))
        items.append(_opening(front, "utility", left * 0.78, utility))
    else:
        items.append(_opening(front, "utility", left / 2, utility))
    items.append(_opening(front, "garage", entry - 2.75, (2.9, 0, 2.4)))
    span = front.length - entry
    count = 2 if span >= (7 if panoramic else 5.5) else 1
    kitchen = (2.1, 0.9, 1.5) if panoramic else (1.25, 0.9, 1.45)
    for i in range(count):
        c = entry + 0.5 + (span - 0.5) * (i + 0.5) / count
        c = max(c, entry + items[0].width_m / 2 + CORNER_MARGIN_M + kitchen[0] / 2)
        items.append(_opening(front, "kitchen" if not i else "kitchen-2", c, kitchen))
    return items, street_view


def fenestration(
    plan: PlanIR, recipe: Recipe, rule: StyleArchitecturalRule, draw: float, garage: bool
) -> tuple[PlanIR, RoomGraph]:
    if plan.openings or plan.mode is not PlanMode.BLANK_CUBE:
        raise ValueError("Разметка допустима только на пустой оболочке")
    front = WallAxis.along(plan.walls[0])
    items, street_view = _street(front, rule, draw, garage)
    panoramic = rule.trim_kind is TrimKind.NONE
    main = plan.wings[0]
    for side, axis in outlets(plan).items():
        if side is YardPlacementSide.REAR:
            width = min(2.5 if panoramic else 1.5, (axis.length - 2) / 2 - CORNER_MARGIN_M)
            for i, c in enumerate(
                (axis.length / 2 - 1 - width / 2, axis.length / 2 + 1 + width / 2)
            ):
                items.append(_opening(axis, f"garden-{i}", c, (width, 0.25, 2.1)))
        else:
            items.extend(_side_windows(axis, recipe, main.eave_height_m, panoramic))
    levels = {w.wing_id: w.full_storeys for w in plan.wings}
    pitch = main.eave_height_m / main.full_storeys
    upper = []
    for wall in plan.walls:
        axis = WallAxis.along(wall)
        if levels[wall.wing_id] == 2 and axis.length >= 4:
            items.extend(_upper_row(axis, pitch, panoramic, items))
            upper.append(axis)
    base = plan.model_copy(update={"mode": PlanMode.WITH_OPENINGS, "openings": tuple(items)})
    return base, room_graph(base, recipe, street_view, upper)


def doors(
    plan: PlanIR, yard: YardLayout, rule: StyleArchitecturalRule, garage: bool, *, service: bool
) -> tuple[PlanIR, dict[str, DoorKind]]:
    axes = outlets(plan)
    side = next(c.placement_side for c in yard.candidates if c.option_id == yard.chosen_option_id)
    axis = axes[side]
    items = [*plan.openings, _opening(axis, "terrace", round(axis.length / 2, 2), (1.6, 0, 2.2))]
    kinds = {"entry": rule.main_door_kind, "terrace": DoorKind.TERRACE_GLASS}
    if service:
        other = axes[
            YardPlacementSide.SIDE_RIGHT
            if side is YardPlacementSide.SIDE_LEFT
            else YardPlacementSide.SIDE_LEFT
        ]
        items.append(_opening(other, "service", other.length / 2, (1, 0, 2.1)))
        kinds["service"] = DoorKind.SERVICE_SIDE
    if garage:
        kinds["garage"] = DoorKind.GARAGE_GATE
    ordered = sorted(items, key=lambda o: (o.wall_id, o.opening_id))
    return plan.model_copy(update={"openings": tuple(ordered)}), kinds


def terrace_contact(graph: RoomGraph, plan: PlanIR, kinds: dict[str, DoorKind]) -> RoomGraph:
    # Главный вход тоже бывает стеклянным. Вторая дверь определяется после выбора двора.
    terrace = next(
        o
        for o in plan.openings
        if not o.is_main_entrance
        and o.opening_id in kinds
        and kinds[o.opening_id] is DoorKind.TERRACE_GLASS
    )
    rooms = []
    for room in graph.rooms:
        if room.role is RoomRole.LIVING and room.storey_index == 1 and not room.in_attic:
            if terrace.wall_id not in room.wall_ids:
                room = room.model_copy(update={"wall_ids": (*room.wall_ids, terrace.wall_id)})
        rooms.append(room)
    return graph.model_copy(update={"rooms": tuple(rooms)})


def _upper_bedrooms(axes: list[WallAxis]) -> list[tuple[str, ...]]:
    # В одной угловой спальне допустимы два ряда у смежных внешних стен.
    # Не объединяем окна по разные стороны двора или через границу крыла.
    groups = []
    previous = None
    for axis in axes:
        if (
            previous is not None
            and previous.wall.wing_id == axis.wall.wing_id
            and previous.wall.end == axis.wall.start
            and previous.dx * axis.dy - previous.dy * axis.dx > 0
        ):
            groups[-1] = (previous.wall.wall_id, axis.wall.wall_id)
            previous = None
        else:
            groups.append((axis.wall.wall_id,))
            previous = axis
    return groups


def room_graph(plan: PlanIR, recipe: Recipe, street_view: bool, upper: list[WallAxis]) -> RoomGraph:
    front = plan.walls[0].wall_id
    sides = (plan.walls[1].wall_id, plan.walls[-1].wall_id)
    garden = outlets(plan)[YardPlacementSide.REAR].wall.wall_id
    rooms = []
    edges = []
    hubs = {}

    def add(role: RoomRole, walls: tuple[str, ...], level: int = 1, attic: bool = False) -> None:
        node = _room(role, walls, level, attic)
        if role is RoomRole.BEDROOM and level == 2 and not attic:
            node = node.model_copy(update={"room_id": f"{node.room_id}-{walls[0]}"})
        rooms.append(node)
        if role is RoomRole.CORRIDOR:
            hubs[level] = node.room_id
            if level > 1:
                edges.append((hubs[level - 1], node.room_id))
        else:
            edges.append((hubs[level], node.room_id))

    add(RoomRole.CORRIDOR, (front,))
    add(RoomRole.LIVING, (*sides, garden, front) if street_view else (*sides, garden))
    add(RoomRole.KITCHEN, (front, sides[0]))
    add(RoomRole.UTILITY, (front, sides[1]))
    add(RoomRole.BATHROOM, sides)
    if recipe.full_storeys == 2:
        add(RoomRole.CORRIDOR, (front,), 2)
        add(RoomRole.BATHROOM, (front,), 2)
        for walls in _upper_bedrooms(upper):
            add(RoomRole.BEDROOM, walls, 2)
    else:
        add(RoomRole.BEDROOM, sides)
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
