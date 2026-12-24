"""Observations available before building the proposal or the edit."""

from tools.hybrid.gf861.v3 import policy_dsl

USES = ("living", "bedroom", "kitchen")
FIELDS = {
    "style": policy_dsl.STYLES,
    "roof": policy_dsl.ROOFS,
    "material": policy_dsl.MATERIALS,
    "secondary": policy_dsl.MATERIALS,
    "finish": policy_dsl.FINISHES,
    "composition": policy_dsl.COMPOSITIONS,
    "rhythm": policy_dsl.RHYTHMS,
    "profile": policy_dsl.PROFILES,
    "order": policy_dsl.ORDERS,
}
GATES = ("living", "other", "street", "aligned", "rhythm", "proportions")
MAX_ROOMS = 32


def one(value, items):
    return [int(value == x) for x in items]


def room_features(room):
    walls = room["walls"]
    windows = [win for w in walls for win in w["windows"]]
    return [
        1,
        *one(room["type"], USES),
        room["floor"] / 2,
        room["area"] / 40,
        len(walls) / 3,
        sum(w["length"] for w in walls) / 12,
        len(windows) / 4,
        sum(w["width"] for w in windows) / 5,
        max((w["width"] for w in windows), default=0) / 2,
        sum(bool(w["neighbours"]) for w in walls) / 2,
        sum(len(w["windows"]) for w in walls if w["orientation"] == "street") / 3,
    ]


def geometry(graph):
    out = [
        graph["floors"] / 2,
        len(graph["walls"]) / 10,
        len(graph["neighbours"]) / 2,
        int(graph["baseline"]["source"] == "catalogue"),
    ]
    for kind in USES:
        rooms = [room_features(r) for r in graph["rooms"] if r["type"] == kind]
        out.extend([len(rooms) / 5])
        for column in range(5, 13):
            values = [r[column] for r in rooms] or [0]
            out.extend((min(values), max(values)))
    return out


def operation(graph, p):
    op = next(iter(p["ops"]), {})
    room = next((r for r in graph["rooms"] if r["id"] == op.get("room")), None)
    return [
        *one(op.get("op"), ("remove", "split", "shift")),
        op.get("dx", 0),
        int(op.get("wall") == 0),
        *(room_features(room) if room else [0] * 13),
    ]


def design(graph, p):
    out = [val for k, options in FIELDS.items() for val in one(p[k], options)]
    out.extend([int(k in p["decor"]) for k in (5, 11, 109, 98, 36, 132, 110, 41)])
    return out + [len(p["bands"]), *operation(graph, p)]


def observation(graph, context, program):
    return [*context, *design(graph, program)]


def observed_rooms(graph, passport, target):
    lookup = {r["id"]: r for r in passport["rooms"]}
    result = []
    for r in graph["rooms"]:
        data = lookup[r["id"]]
        values = [
            (data["lux"] or 0) / 400,
            (data["rays201"] or 0) / 47,
            len(data["windows"]) / 4,
            int(bool(data["failed"])),
            int(target == r["id"]),
            int(any(w["neighbour"] and not w["own"] for w in data["windows"])),
        ]
        result.append(room_features(r) + values)
    if len(result) > MAX_ROOMS:
        raise ValueError("Too many rooms")
    return result + [[0] * len(result[0])] * (MAX_ROOMS - len(result))


def revision(graph, context, parent, delta):
    p, passport = parent["dsl"], parent["passport"]
    q = {**p, **delta}
    target = next(iter(q["ops"]), {}).get("room")
    state = [passport[k] for k in ("ok", "eligible", "score", "full")]
    state.extend(int(k in passport["failedGates"]) for k in GATES)
    state.extend(int(k in delta) for k in policy_dsl.DSL_FIELDS)
    state.extend([len(passport["skipped"]) / 10, len(passport["neighbourConflicts"]) / 5])
    x = observation(graph, context, q) + design(graph, p) + state
    return x, observed_rooms(graph, passport, target)
