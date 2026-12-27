"""Грамматика независимых указаний об окнах, до привязки к плану."""

import re

from lume.intent.models import Action, Clause, Conflict, Reason, Side, Size

_BREAK = re.compile(r",?\s+\b(?:а|но|but)\s+|,?\s+(?:и|and)\s+(?=(?:в|на|in|on)\b)")
_WINDOW = re.compile(r"\b(?:окн\w*|окон\w*|windows?)\b")
_NEGATIVE = re.compile(r"\b(?:без|нет|не|запрет\w*|нельзя|no|without|not|forbid\w*|don't)\b")
_SIDES = {
    Side.NORTH: r"север|north",
    Side.EAST: r"восток|восточ|east",
    Side.WEST: r"запад|west",
    Side.SOUTH: r"юг|южн|south",
}
_NUMBER = r"-?\d+(?:[.,]\d+)?"
_PAIR = re.compile(rf"({_NUMBER})\s*(?:м|m)?\s*[xх×]\s*({_NUMBER})\s*(мм|mm|см|cm)?")
_ROOM = re.compile(
    r"\b(?:в|на(?=\s+кухн)|in|кроме|except(?: for)?)\s+(?:the\s+)?"
    r"((?:детск\w+\s+спальн\w+|child(?:ren)?'s bedroom|living room|[\w-]+))"
)


def _size(text: str) -> Size | None:
    pairs = _PAIR.findall(text)
    if len(pairs) > 1 or re.search(r"\d\s*[xх×]", _PAIR.sub("", text)):
        raise Conflict(Reason.INVALID_VALUE, "size")
    if not pairs:
        return None
    width, height, unit = pairs[0]
    scale = {"": 1, "mm": 1000, "мм": 1000, "см": 100, "cm": 100}[unit]
    return Size(
        width_m=float(width.replace(",", ".")) / scale,
        height_m=float(height.replace(",", ".")) / scale,
    )


def _single[T](names: list[T], field: str) -> T | None:
    if len(set(names)) > 1:
        raise Conflict(Reason.ADDRESS, field)
    return next(iter(names), None)


def _side(text: str) -> Side | None:
    sides = [side for side, pattern in _SIDES.items() if re.search(rf"\b(?:{pattern})", text)]
    return _single(sides, "side")


def _room(text: str) -> str | None:
    return _single([name for name in _ROOM.findall(text) if _side(name) is None], "room")


def _clauses(part: str, shared_ban: bool) -> tuple[Clause, ...]:
    main, *exceptions = re.split(r"\b(?:кроме|except(?: for)?)\b", part)
    extra = "кроме " + exceptions[0] if exceptions else ""
    exception = _room(extra)
    if exceptions and (not exception or len(exceptions) > 1):
        raise Conflict(Reason.ADDRESS, "exception")
    action = Action.FORBID if shared_ban or _NEGATIVE.search(main) else Action.REQUIRE
    clause = Clause(
        action=action, side=_side(main), room=_room(main), exception=exception, size=_size(main)
    )
    explicit = _size(extra)
    if explicit or _WINDOW.search(extra):
        return clause, Clause(
            action=Action.REQUIRE, room=exception, side=clause.side, exception=None, size=explicit
        )
    return (clause,)


GRID = re.compile(r"(?:перепл[её]т\w*|сетка|grid|muntins?)\s+(\d+)\s*[xх×]\s*(\d+)")


def opening_clauses(text: str) -> tuple[Clause, ...]:
    clauses = []
    for sentence in re.split(r"[;\n]", GRID.sub("", text)):
        parts = _BREAK.split(sentence)
        signs = [bool(_NEGATIVE.search(p)) for p in parts if _WINDOW.search(p)]
        for part in parts:
            addressed = _ROOM.search(part) or _side(part)
            if _WINDOW.search(part) or (signs and addressed):
                shared = not _WINDOW.search(part) and not _PAIR.search(part) and all(signs)
                clauses.extend(_clauses(part, shared))
    return tuple(clauses)
