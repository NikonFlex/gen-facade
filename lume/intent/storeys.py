"""Этажность относится ко всему дому либо к именованному крылу."""

import re

from lume.contracts.inputs import PlanIR, UserOverride
from lume.intent.models import Conflict, OverrideField, Reason

_FLOORS = re.compile(
    r"(?:(?:крыло|wing)\s+([\w-]+)\s*[:—-]?\s*)?"
    r"\b(\d+(?:\s*\+\s*\d+)*|one|two|three|один|два|три|одно|двух|тр[её]х)[ -]*"
    r"(?:этаж\w*|floors?|storeys?|stories|story)\b"
)
_WORDS = {
    "одно": "1",
    "двух": "2",
    "трех": "3",
    "трёх": "3",
    "один": "1",
    "one": "1",
    "два": "2",
    "two": "2",
    "три": "3",
    "three": "3",
}
_HOUSE = "house"


def _requests(text: str, wings: dict[str, int]) -> list[tuple[str, str]]:
    values = []
    for name, count in _FLOORS.findall(text):
        parts = count.split("+")
        if len(parts) > 1:
            if name or len(parts) != len(wings):
                raise Conflict(Reason.STOREYS, "full_storeys", "wings")
            values.extend(zip(map(str.casefold, wings), parts, strict=True))
        else:
            values.append((name if name else _HOUSE, _WORDS[count] if count in _WORDS else count))
    return values


def wing_counts(
    plan: PlanIR, text: str, total: int | None, overrides: tuple[UserOverride, ...]
) -> tuple[tuple[str, int], ...]:
    wings = {w.wing_id: w.full_storeys for w in plan.wings}
    names = {key.casefold(): key for key in wings}
    requests = _requests(text, wings)
    if total is not None:
        requests.append((_HOUSE, str(total)))
    requests.extend(
        (o.target_id.casefold(), o.value_text)
        for o in overrides
        if OverrideField(o.field_name) is OverrideField.STOREYS
    )
    assigned: dict[str, int] = {}
    invalid = [
        value
        for key, value in requests
        if (key not in names and key != _HOUSE) or not re.fullmatch("[12]", value.strip())
    ]
    if invalid or not wings or len(names) != len(plan.wings):
        raise Conflict(Reason.STOREYS, "full_storeys", *(f"{k}={v}" for k, v in requests))
    for key, value in requests:
        for wing in wings if key == _HOUSE else (names[key],):
            if wing in assigned and assigned[wing] != int(value):
                raise Conflict(Reason.STOREYS, "full_storeys", wing, str(assigned[wing]), value)
            assigned[wing] = int(value)
    return tuple((wings | assigned).items())
