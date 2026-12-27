"""Адрес окна — пересечение стены и комнаты. Исключения вычитаются из этой области."""

import math
import re
from itertools import combinations

from lume.contracts.enums import PlanMode, RoomRole
from lume.contracts.inputs import PlanIR, PlanOpening, WallSegment
from lume.intent.models import (
    Action,
    BoundClause,
    Clause,
    Conflict,
    IntentContext,
    ParsedBrief,
    Reason,
    Side,
    Target,
)


def _faces(wall: WallSegment, plan: PlanIR, north: float | None) -> Side:
    # Север отсчитывается от +Y по часовой стрелке. Знак площади задаёт обход.
    area = sum(w.start.x * w.end.y - w.start.y * w.end.x for w in plan.walls)
    dx, dy = wall.end.x - wall.start.x, wall.end.y - wall.start.y
    if north is None or not area or not (dx or dy):
        raise Conflict(Reason.ADDRESS, "north_azimuth_deg", wall.wall_id)
    normal = math.degrees(math.atan2(dy, -dx)) + (180 if area < 0 else 0)
    return tuple(Side)[math.floor((normal - north + 45) / 90) % 4]


_ROLES = {
    RoomRole.BEDROOM: r"спальн|bedroom",
    RoomRole.KITCHEN: r"кухн|kitchen",
    RoomRole.LIVING: r"гостин|living",
    RoomRole.BATHROOM: r"ванн|bathroom",
    RoomRole.CORRIDOR: r"коридор|corridor",
    RoomRole.UTILITY: r"подсоб|utility",
}


def _stem(name: str) -> str:
    return re.sub(r"(?:ая|ой|яя|ей|я|е|ы|и)\b", "", name.casefold())


def _room_id(name: str | None, context: IntentContext) -> str | None:
    if name is None:
        return None
    ids = {key for alias, key in context.room_names if _stem(name) == _stem(alias)}
    if not ids:
        ids = {
            r.room_id
            for r in context.graph.rooms
            if r.room_id.casefold() == name or re.match(_ROLES[r.role], name)
        }
    if len(ids) != 1:
        raise Conflict(Reason.ADDRESS, "room", name)
    return ids.pop()


def _targets(plan: PlanIR, context: IntentContext, side: Side | None) -> tuple[Target, ...]:
    result = []
    for wall in plan.walls:
        if side is not None and _faces(wall, plan, context.north_azimuth_deg) is not side:
            continue
        rooms = [r.room_id for r in context.graph.rooms if wall.wall_id in r.wall_ids]
        result.extend(Target(wall_id=wall.wall_id, room_id=r) for r in rooms or [None])
    return tuple(result)


def _bind(clause: Clause, plan: PlanIR, context: IntentContext) -> BoundClause:
    room = _room_id(clause.room, context)
    exception = _room_id(clause.exception, context)
    scope = tuple(
        t for t in _targets(plan, context, clause.side) if room is None or t.room_id == room
    )
    if not scope or (exception is not None and all(t.room_id != exception for t in scope)):
        raise Conflict(Reason.ADDRESS, "intersection")
    targets = tuple(t for t in scope if exception is None or t.room_id != exception)
    return BoundClause(**clause.model_dump(), targets=targets)


def _check_window(
    window: PlanOpening, clause: BoundClause, known: set[str | None], context: IntentContext
) -> None:
    rooms = {t.room_id for t in clause.targets if t.wall_id == window.wall_id}
    bindings = {room for key, room in context.opening_rooms if key == window.opening_id}
    if len(bindings) > 1 or bindings - known or (not bindings and rooms != known):
        raise Conflict(Reason.ADDRESS, "opening_rooms", window.opening_id)
    size = clause.size
    mismatch = size and (size.width_m, size.height_m) != (window.width_m, window.height_m)
    if (not bindings or rooms & bindings) and (clause.action is Action.FORBID or mismatch):
        raise Conflict(Reason.FIXED_OPENING, window.opening_id, "clauses")


def bind_openings(
    parsed: ParsedBrief, plan: PlanIR, context: IntentContext
) -> tuple[BoundClause, ...]:
    clauses = tuple(_bind(c, plan, context) for c in parsed.clauses)
    for left, right in combinations(clauses, 2):
        different = left.size and right.size and left.size != right.size
        if (left.action is not right.action or different) and set(left.targets) & set(
            right.targets
        ):
            raise Conflict(Reason.CONFLICT, "clauses")
    if plan.mode is PlanMode.WITH_OPENINGS:
        targets = _targets(plan, context, None)
        for window in (w for w in plan.openings if not w.is_main_entrance):
            known = {t.room_id for t in targets if t.wall_id == window.wall_id}
            for clause in (c for c in clauses if window.wall_id in {t.wall_id for t in c.targets}):
                _check_window(window, clause, known, context)
    return clauses
