"""Проверка всего исходного плана предшествует фильтру режима."""

import math
from dataclasses import replace

from shapely import Polygon

from lume import contracts
from lume.contracts.enums import PIXEL_FORMATS
from lume.ingest.models import MetricPlan, PlanInput, PlanOptions, RoomTopology, main_wing


def extract_room_graph(plan: contracts.PlanIR, rooms: RoomTopology) -> contracts.RoomGraph:
    walls = {w.wall_id for w in plan.walls}
    names = set()
    for room in rooms.rooms:
        if room.room_id in names or not walls.issuperset(room.wall_ids):
            raise ValueError(f"Комната или стена: {room.room_id} {room.wall_ids}")
        names.add(room.room_id)
    edges = set()
    for a, b in rooms.adjacencies:
        if a == b or not {a, b} <= names:
            raise ValueError(f"Некорректная связь {a}, {b}")
        edges.add((min(a, b), max(a, b)))
    return contracts.RoomGraph(
        rooms=tuple(sorted(rooms.rooms, key=lambda r: r.room_id)), adjacencies=tuple(sorted(edges))
    )


def _walls(data: MetricPlan, wings: tuple[contracts.WingSpec, ...]) -> dict[str, float]:
    lengths = {}
    ids = {w.wing_id for w in wings}
    for i, wall in enumerate(data.walls):
        if wall.start != data.walls[i - 1].end:
            raise ValueError(f"Контур не замкнут у {wall.wall_id}")
        if wall.wall_id in lengths or wall.wing_id not in ids or len(ids) != len(wings):
            raise ValueError(f"Конфликт стены {wall.wall_id} или крыла {wall.wing_id}")
        lengths[wall.wall_id] = math.hypot(wall.end.x - wall.start.x, wall.end.y - wall.start.y)
    if len(lengths) < 3 or not all(lengths.values()):
        raise ValueError("Вырожденный контур")
    return lengths


def _shape(data: MetricPlan) -> contracts.ContourShape:
    pts = [complex(w.start.x, w.start.y) for w in data.walls]
    poly = Polygon([(p.real, p.imag) for p in pts])
    if not poly.is_valid or not poly.area:
        raise ValueError("Некорректный контур")
    edges = [p - pts[i - 1] for i, p in enumerate(pts)]
    angles = [edge / edges[i - 1] for i, edge in enumerate(edges)]
    if all(abs(a.real) < 1e-10 for a in angles):
        if len(pts) == 4:
            return contracts.ContourShape.RECTANGLE
        if len(pts) == 6:
            return contracts.ContourShape.L_SHAPE
        inward = [(a.imag > 0) != poly.exterior.is_ccw for a in angles]
        if len(pts) == 8 and any(flag and inward[i - 1] for i, flag in enumerate(inward)):
            return contracts.ContourShape.U_SHAPE
    return contracts.ContourShape.COMPLEX


def _entrance(data: MetricPlan, lengths: dict[str, float]) -> str:
    seen = {}
    for o in data.openings:
        end = o.offset_m + o.width_m
        if end > lengths[o.wall_id] + 1e-12 or o.opening_id in seen:
            raise ValueError(f"Противоречивый проём {o.opening_id}")
        for prev in seen.values():
            if (
                prev.wall_id == o.wall_id
                and prev.offset_m < end
                and o.offset_m < prev.offset_m + prev.width_m
            ):
                raise ValueError(f"Пересечение проёмов {prev.opening_id}, {o.opening_id}")
        seen[o.opening_id] = o
    if not data.door_opening_ids:
        raise ValueError("Нет входа на наружном контуре")
    return min(data.door_opening_ids, key=lambda k: (seen[k].width_m, k))


def _zones(data: MetricPlan, lengths: dict[str, float]) -> tuple[contracts.ForbiddenZone, ...]:
    zones = []
    for p in data.partitions:
        if not p.start_m < p.end_m <= lengths[p.wall_id]:
            raise ValueError(f"Перегородка вне {p.wall_id}")
        if p.storey_index == 1:
            zones.append(contracts.ForbiddenZone(**p.model_dump(exclude={"storey_index"})))
    return tuple(zones)


def _wings(data: MetricPlan, options: PlanOptions) -> tuple[contracts.WingSpec, ...]:
    count = options.full_storeys if data.full_storeys is None else data.full_storeys
    if not 1 <= count <= 2 or not 1 <= options.full_storeys <= 2:
        raise ValueError("Допустимы один или два полных этажа")
    if data.wings is not None:
        return data.wings
    return (main_wing(replace(options, full_storeys=count), options.storey_height_m * count),)


def normalize(
    data: MetricPlan,
    source: tuple[contracts.InputFormat, contracts.Transform4x4 | None],
    mode: contracts.PlanMode,
    options: PlanOptions,
) -> PlanInput:
    fmt, matrix = source
    wings = _wings(data, options)
    lengths = _walls(data, wings)
    shape = _shape(data)
    openings = _selected(data, lengths, mode)
    origin = contracts.ScaleOrigin
    plan = contracts.PlanIR(
        plan_id=data.plan_id,
        input_format=fmt,
        mode=mode,
        contour_shape=shape,
        scale_origin=origin.DOOR_090_CALIBRATED if fmt in PIXEL_FORMATS else origin.METRIC_NATIVE,
        building_kind=data.building_kind,
        wings=wings,
        walls=data.walls,
        openings=openings,
        forbidden_zones_floor1=_zones(data, lengths),
        alignment_transform=matrix,
    )
    return _detail(plan, data)


def _selected(data: MetricPlan, lengths: dict[str, float], mode: contracts.PlanMode):
    entry = _entrance(data, lengths)
    items = sorted(data.openings, key=lambda o: o.opening_id != entry)
    selected = items[:1] if mode is contracts.PlanMode.BLANK_CUBE else items
    return tuple(
        contracts.PlanOpening.model_validate(
            o.model_dump() | dict(is_main_entrance=o.opening_id == entry)
        )
        for o in selected
    )


def _detail(plan: contracts.PlanIR, data: MetricPlan) -> PlanInput:
    doors = data.door_opening_ids.intersection(o.opening_id for o in plan.openings)
    return PlanInput(
        plan=plan,
        room_graph=extract_room_graph(plan, data.rooms),
        door_opening_ids=doors,
        warnings=_warnings(plan, doors),
    )


def _warnings(plan: contracts.PlanIR, doors: frozenset[str]) -> tuple[str, ...]:
    return tuple(
        o.opening_id
        for o in plan.openings
        if o.opening_id not in doors
        and any(
            z.wall_id == o.wall_id and o.offset_m < z.end_m and o.offset_m + o.width_m > z.start_m
            for z in plan.forbidden_zones_floor1
        )
    )
