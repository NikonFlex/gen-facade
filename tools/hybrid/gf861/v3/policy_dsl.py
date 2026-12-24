"""Контракт 12-польного DSL, шаблоны decor/bands и жёсткие маски по образцу v2/dsl.mjs."""

import math
from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class Field(StrEnum):
    ROOF = "roof"
    MATERIAL = "material"
    DECOR = "decor"
    FINISH = "finish"


class Preset(StrEnum):
    BASE = "base"
    GABLE = "gable"


EPS = 1e-7
OVERLAP_EPS = 1e-8
GRID_STEP = 0.05
MIN_BAND_W = 0.5
MIN_BAND_H = 0.25
MAX_BANDS = 2
MAX_DECOR = 10
MAX_OPS = 3
MIN_GAP = 0.45
EDGE_MARGIN = 0.15
SPLIT_GAP = 0.6
DEFAULT_LEVEL = 3.3
SECONDARY_PLACEHOLDER = "__secondary__"

DSL_FIELDS = [
    "style",
    "roof",
    "material",
    "secondary",
    "finish",
    "bands",
    "decor",
    "composition",
    "rhythm",
    "profile",
    "order",
    "ops",
]
BAND_FIELDS = ["wall", "from", "to", "bottom", "top", "role", "material"]
BAND_ROLES = ["main", "accent", "plinth", "door", "trim", "roof"]
STYLES = list(range(1, 25))
ROOFS = ["flat", "shed", "gable", "hip"]
MATERIALS = [
    "plaster",
    "concrete",
    "slats",
    "metal",
    "cassette",
    "panel_grid",
    "stone",
    "ashlar",
    "brick",
    "wood",
    "siding",
]
MODERN_MATERIALS = {"plaster", "concrete", "slats", "metal", "cassette", "panel_grid"}
CLASSIC_MATERIALS = {"plaster", "stone", "ashlar"}
COLUMN_CODES = {5, 6, 7, 89}
FINISHES = ["plain", "base", "entry", "wings"]
COMPOSITIONS = ["balanced", "open", "quiet"]
RHYTHMS = ["paired", "regular"]
PROFILES = ["wide", "tall", "narrow", "band"]
ORDERS = ["observe", "entry", "gable"]
BANNED_DECOR = [21, 30, 35, 175]
VALID_DECOR = [code for code in range(1, 184) if code not in BANNED_DECOR]
VALID_DECOR_SET = set(VALID_DECOR)
OP_ACTIONS = ["shift_neg", "shift_pos", "split", "remove"]
OP_TYPES = ["shift", "split", "remove"]
SHIFT_DX = (-0.4, 0.4)

CAT_FIELDS = [
    "style",
    "roof",
    "material",
    "secondary",
    "finish",
    "bands",
    "decor",
    "composition",
    "rhythm",
    "profile",
    "order",
]

# Точные 9 ниш v0.3: composition=[balanced,open,quiet][n%3],
# rhythm=[regular,paired,regular][floor(n/3)], order=[observe,entry,entry][floor(n/3)].
NICHE_PRESETS = tuple(
    (
        COMPOSITIONS[n % 3],
        ("regular", "paired", "regular")[n // 3],
        ("observe", "entry", "entry")[n // 3],
    )
    for n in range(9)
)

DEFAULT_DECOR_TEMPLATES: tuple[tuple[int, ...], ...] = (
    (),
    (5, 11),
    (5, 109),
    (98,),
    (132,),
    (36, 98),
    (110, 140),
    (41, 42),
)

EXPLICIT_INTENT_MASKS: dict[str, str | None] = {
    "light": None,
    "private": None,
    "modern": "roof in {'flat', 'shed'}",
    "classic": None,
    "banColumns": "decor excludes {5, 6, 7, 89}",
    "modernMaterials": "material in MODERN_MATERIALS (if classicMaterials=0)",
    "classicMaterials": "material in CLASSIC_MATERIALS (if modernMaterials=0)",
}

DEFAULT_BAND_TEMPLATES: tuple[tuple[dict[str, Any], ...], ...] = (
    (),
    (
        {
            "wall": 1,
            "from": 0.0,
            "to": 0.5,
            "bottom": 0.2,
            "top": 0.65,
            "role": "accent",
            "material": SECONDARY_PLACEHOLDER,
        },
    ),
)

MAX_DECOR_TEMPLATES = 64
MAX_BAND_TEMPLATES = 32


def _snap_grid(value: float) -> float:
    return round(round(value / GRID_STEP) * GRID_STEP, 9)


def _is_on_grid(value: float) -> bool:
    return abs(value / GRID_STEP - round(value / GRID_STEP)) <= 1e-6


def _overlap(a: float, b: float, c: float, d: float) -> float:
    return max(0.0, min(b, d) - max(a, c))


def _floor_of(opening: dict[str, Any], level: float) -> int:
    return 1 + int(math.floor((opening["b"] + EPS) / level))


def _canonical_decor(decor: list[int] | tuple[int, ...]) -> tuple[int, ...]:
    codes = sorted(set(int(c) for c in decor))
    if len(codes) > MAX_DECOR or any(c not in VALID_DECOR_SET for c in codes):
        return ()
    return tuple(codes)


def _canonical_band_key(band_tuple: tuple[dict[str, Any], ...]) -> str:
    parts = [
        (
            b["wall"],
            round(float(b["from"]), 4),
            round(float(b["to"]), 4),
            round(float(b["bottom"]), 4),
            round(float(b["top"]), 4),
            b["role"],
            b["material"],
        )
        for b in band_tuple
    ]
    return repr(parts)


def extract_band_template(
    bands: list[dict[str, Any]],
    secondary: str,
) -> tuple[dict[str, Any], ...]:
    items = []
    for band in bands:
        mat = SECONDARY_PLACEHOLDER if band["material"] == secondary else band["material"]
        items.append(
            {
                "wall": int(band["wall"]),
                "from": round(float(band["from"]), 4),
                "to": round(float(band["to"]), 4),
                "bottom": round(float(band["bottom"]), 4),
                "top": round(float(band["top"]), 4),
                "role": str(band["role"]),
                "material": str(mat),
            }
        )
    return tuple(items)


@dataclass(frozen=True)
class Vocab:
    """Словарь полей 12-польного DSL с шаблонами decor/bands."""

    styles: tuple[int, ...] = tuple(STYLES)
    roofs: tuple[str, ...] = tuple(ROOFS)
    materials: tuple[str, ...] = tuple(MATERIALS)
    secondaries: tuple[str, ...] = tuple(MATERIALS)
    finishes: tuple[str, ...] = tuple(FINISHES)
    band_templates: tuple[tuple[dict[str, Any], ...], ...] = DEFAULT_BAND_TEMPLATES
    decor_templates: tuple[tuple[int, ...], ...] = DEFAULT_DECOR_TEMPLATES
    compositions: tuple[str, ...] = tuple(COMPOSITIONS)
    rhythms: tuple[str, ...] = tuple(RHYTHMS)
    profiles: tuple[str, ...] = tuple(PROFILES)
    orders: tuple[str, ...] = tuple(ORDERS)

    def choices(self, field: str) -> tuple[Any, ...]:
        mapping = {
            "style": self.styles,
            "roof": self.roofs,
            "material": self.materials,
            "secondary": self.secondaries,
            "finish": self.finishes,
            "bands": self.band_templates,
            "decor": self.decor_templates,
            "composition": self.compositions,
            "rhythm": self.rhythms,
            "profile": self.profiles,
            "order": self.orders,
        }
        return mapping[field]

    def field_size(self, field: str) -> int:
        return len(self.choices(field))

    @classmethod
    def from_defaults(cls) -> "Vocab":
        return cls()

    @classmethod
    def from_rows(cls, rows: list[dict[str, Any]]) -> "Vocab":
        decor_list: list[tuple[int, ...]] = list(DEFAULT_DECOR_TEMPLATES)
        decor_seen = set(decor_list)
        band_list: list[tuple[dict[str, Any], ...]] = list(DEFAULT_BAND_TEMPLATES)
        band_seen = {_canonical_band_key(b) for b in band_list}
        for row in rows:
            if not row.get("ok"):
                continue
            dsl = row.get("dsl", {})
            d_tmpl = _canonical_decor(dsl.get("decor", []))
            if d_tmpl not in decor_seen and len(decor_list) < MAX_DECOR_TEMPLATES:
                decor_seen.add(d_tmpl)
                decor_list.append(d_tmpl)
            b_tmpl = extract_band_template(dsl.get("bands", []), dsl.get("secondary", ""))
            b_key = _canonical_band_key(b_tmpl)
            can_add = (
                len(b_tmpl) <= MAX_BANDS
                and b_key not in band_seen
                and len(band_list) < MAX_BAND_TEMPLATES
            )
            if can_add:
                band_seen.add(b_key)
                band_list.append(b_tmpl)
        return cls(decor_templates=tuple(decor_list), band_templates=tuple(band_list))

    def to_dict(self) -> dict[str, Any]:
        return {
            "decor_templates": [list(t) for t in self.decor_templates],
            "band_templates": [[dict(b) for b in t] for t in self.band_templates],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Vocab":
        decor = tuple(tuple(int(c) for c in t) for t in data["decor_templates"])
        bands = tuple(tuple(dict(b) for b in t) for t in data["band_templates"])
        return cls(decor_templates=decor, band_templates=bands)


def graph_level(graph: dict[str, Any]) -> float:
    val = graph.get("level")
    if isinstance(val, (int, float)) and math.isfinite(val) and val > 0:
        return float(val)
    return DEFAULT_LEVEL


def graph_eave(graph: dict[str, Any]) -> float:
    return graph_level(graph) * max(1, int(graph.get("floors", 1)))


def graph_has_wings(graph: dict[str, Any]) -> bool:
    return bool(graph.get("hasWings") or graph.get("wings"))


def materialize_bands(
    template: tuple[dict[str, Any], ...] | list[dict[str, Any]],
    graph: dict[str, Any],
    finish: str,
    secondary: str = "wood",
) -> list[dict[str, Any]]:
    del finish, graph
    out: list[dict[str, Any]] = []
    for band in template:
        mat = secondary if band["material"] == SECONDARY_PLACEHOLDER else band["material"]
        out.append(
            {
                "wall": int(band["wall"]),
                "from": round(float(band["from"]), 4),
                "to": round(float(band["to"]), 4),
                "bottom": round(float(band["bottom"]), 4),
                "top": round(float(band["top"]), 4),
                "role": str(band["role"]),
                "material": str(mat),
            }
        )
    return out


def _single_band_valid(
    band: dict[str, Any],
    walls: list[dict[str, Any]],
    level: float,
    eave: float,
    finish: str,
) -> bool:
    wall_idx = band["wall"]
    if not isinstance(wall_idx, int) or wall_idx < 0 or wall_idx >= len(walls):
        return False
    if band["role"] not in BAND_ROLES or band["material"] not in MATERIALS:
        return False
    nums = [band["from"], band["to"], band["bottom"], band["top"]]
    if not all(isinstance(v, (int, float)) and math.isfinite(v) and _is_on_grid(v) for v in nums):
        return False
    if not (0 <= band["from"] < band["to"] and 0 <= band["bottom"] < band["top"]):
        return False
    if band["to"] - band["from"] < MIN_BAND_W - OVERLAP_EPS:
        return False
    if band["top"] - band["bottom"] < MIN_BAND_H - OVERLAP_EPS:
        return False
    if band["to"] > walls[wall_idx]["length"] + OVERLAP_EPS or band["top"] > eave + OVERLAP_EPS:
        return False
    if finish == Preset.BASE and band["bottom"] < level - OVERLAP_EPS:
        return False
    return not (finish == "entry" and wall_idx == 0)


def _bands_overlap(a: dict[str, Any], b: dict[str, Any]) -> bool:
    if a["wall"] != b["wall"]:
        return False
    h_ov = _overlap(a["from"], a["to"], b["from"], b["to"])
    v_ov = _overlap(a["bottom"], a["top"], b["bottom"], b["top"])
    return h_ov >= OVERLAP_EPS and v_ov >= OVERLAP_EPS


def bands_valid_for_graph(
    bands: list[dict[str, Any]],
    graph: dict[str, Any],
    finish: str,
) -> bool:
    if len(bands) > MAX_BANDS:
        return False
    walls = graph.get("walls", [])
    level = graph_level(graph)
    eave = graph_eave(graph)
    for i, band in enumerate(bands):
        if not _single_band_valid(band, walls, level, eave, finish):
            return False
        if any(_bands_overlap(prev, band) for prev in bands[:i]):
            return False
    return True


def mask_finish(vocab: Vocab, graph: dict[str, Any]) -> list[bool]:
    allow_wings = graph_has_wings(graph)
    return [f != "wings" or allow_wings for f in vocab.finishes]


def mask_order(vocab: Vocab, roof: str) -> list[bool]:
    return [o != Preset.GABLE or roof == Preset.GABLE for o in vocab.orders]


def mask_band_template(vocab: Vocab, graph: dict[str, Any], finish: str) -> list[bool]:
    mask = []
    for tmpl in vocab.band_templates:
        bands = materialize_bands(tmpl, graph, finish, secondary=MATERIALS[0])
        mask.append(bands_valid_for_graph(bands, graph, finish))
    if not any(mask):
        mask[0] = True
    return mask


def apply_intent_mask(
    field: str,
    base_mask: list[bool],
    vocab: Vocab,
    intent: list[float],
) -> list[bool]:
    """Применяет явные ограничения intent, не допуская пустой маски."""
    if len(intent) != 7:
        return base_mask
    candidate = list(base_mask)
    if field == Field.ROOF and intent[2] >= 0.5:
        allowed_roof = ("flat", "shed")
        candidate = [ok and r in allowed_roof for ok, r in zip(candidate, vocab.roofs, strict=True)]
    elif field == Field.MATERIAL:
        if intent[5] >= 0.5 and intent[6] < 0.5:
            candidate = [
                ok and m in MODERN_MATERIALS
                for ok, m in zip(candidate, vocab.materials, strict=True)
            ]
        elif intent[6] >= 0.5 and intent[5] < 0.5:
            candidate = [
                ok and m in CLASSIC_MATERIALS
                for ok, m in zip(candidate, vocab.materials, strict=True)
            ]
    elif field == Field.DECOR and intent[4] >= 0.5:
        candidate = [
            ok and not any(code in COLUMN_CODES for code in tmpl)
            for ok, tmpl in zip(candidate, vocab.decor_templates, strict=True)
        ]
    return candidate if any(candidate) else base_mask


def match_decor_index(vocab: Vocab, decor: list[int]) -> int:
    key = _canonical_decor(decor)
    if key in vocab.decor_templates:
        return vocab.decor_templates.index(key)
    key_set = set(key)
    best_idx = 0
    best_score = -1.0
    for idx, tmpl in enumerate(vocab.decor_templates):
        t_set = set(tmpl)
        if not key_set and not t_set:
            return idx
        union = len(key_set | t_set)
        score = len(key_set & t_set) / union if union else 0.0
        if score > best_score:
            best_score = score
            best_idx = idx
    return best_idx


def match_band_index(vocab: Vocab, bands: list[dict[str, Any]], secondary: str) -> int:
    if not bands:
        return 0
    target_key = _canonical_band_key(extract_band_template(bands, secondary))
    for idx, tmpl in enumerate(vocab.band_templates):
        if _canonical_band_key(tmpl) == target_key:
            return idx
    return 0


@dataclass(frozen=True)
class OpCandidate:
    slot_idx: int
    room: str
    floor: int
    wall: int
    ordinal: int
    action: str
    op: str
    dx: float | None = None

    def to_dict(self) -> dict[str, Any]:
        base: dict[str, Any] = {
            "room": self.room,
            "floor": self.floor,
            "wall": self.wall,
            "ordinal": self.ordinal,
            "op": self.op,
        }
        if self.op == "shift":
            base["dx"] = self.dx
        return base


def _sort_windows(windows: list[dict[str, float]]) -> None:
    windows.sort(key=lambda w: (w["u"], w["b"], w["width"]))


class OpState:
    """Точное состояние окон и жёсткие маски ops по образцу v2/dsl.mjs:352-444."""

    def __init__(
        self,
        slots: list[dict[str, Any]],
        doors: list[list[dict[str, Any]]],
        level: float,
    ) -> None:
        self.slots = slots
        self.doors = doors
        self.level = level

    @classmethod
    def from_graph(cls, graph: dict[str, Any]) -> "OpState":
        slots: list[dict[str, Any]] = []
        for room in graph.get("rooms", []):
            for wall in room.get("walls", []):
                wins = [
                    {
                        "u": float(w["u"]),
                        "width": float(w["width"]),
                        "b": float(w["b"]),
                        "t": float(w["t"]),
                    }
                    for w in wall.get("windows", [])
                ]
                _sort_windows(wins)
                slots.append(
                    {
                        "room": room["id"],
                        "floor": int(room["floor"]),
                        "wall": int(wall["wall"]),
                        "from": float(wall["from"]),
                        "to": float(wall["to"]),
                        "windows": wins,
                    }
                )
        return cls(slots, list(graph.get("doors", [])), graph_level(graph))

    def _room_window_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for slot in self.slots:
            counts[slot["room"]] = counts.get(slot["room"], 0) + len(slot["windows"])
        return counts

    def _has_gap_conflict(self, other: dict[str, Any], win: dict[str, float]) -> bool:
        min_center_dist = (float(other["width"]) + win["width"]) / 2.0 + MIN_GAP - EPS
        return abs(float(other["u"]) - win["u"]) < min_center_dist

    def _fits(self, slot: dict[str, Any], win: dict[str, float], skip: dict[str, float]) -> bool:
        half = win["width"] / 2.0
        if win["u"] - half < slot["from"] + EDGE_MARGIN - EPS:
            return False
        if win["u"] + half > slot["to"] - EDGE_MARGIN + EPS:
            return False
        wall_idx = slot["wall"]
        wall_doors = self.doors[wall_idx] if wall_idx < len(self.doors) else []
        for door in wall_doors:
            if _floor_of(door, self.level) == slot["floor"] and self._has_gap_conflict(door, win):
                return False
        for other in self.slots:
            if other["wall"] != wall_idx or other["floor"] != slot["floor"]:
                continue
            if any(
                peer is not skip and self._has_gap_conflict(peer, win) for peer in other["windows"]
            ):
                return False
        return True

    def _split_pair(
        self,
        slot: dict[str, Any],
        win: dict[str, float],
    ) -> list[dict[str, float]] | None:
        span = win["width"] + SPLIT_GAP
        if 2.0 * win["width"] + 0.9 > slot["to"] - slot["from"] + EPS:
            return None
        mid = (slot["from"] + slot["to"] - span - win["width"]) / 2.0
        left = _snap_grid(mid) + win["width"] / 2.0
        return [{**win, "u": round(left, 9)}, {**win, "u": round(left + span, 9)}]

    def _window_candidates(
        self,
        slot_idx: int,
        slot: dict[str, Any],
        ordinal: int,
        win: dict[str, float],
        room_count: int,
    ) -> list[OpCandidate]:
        out: list[OpCandidate] = []
        room_id, floor, wall = slot["room"], slot["floor"], slot["wall"]
        for dx, action in zip(SHIFT_DX, ("shift_neg", "shift_pos"), strict=True):
            moved = {**win, "u": round(win["u"] + dx, 9)}
            if self._fits(slot, moved, win):
                cand = OpCandidate(slot_idx, room_id, floor, wall, ordinal, action, "shift", dx)
                out.append(cand)
        pair = self._split_pair(slot, win)
        if pair and all(self._fits(slot, p, win) for p in pair):
            out.append(OpCandidate(slot_idx, room_id, floor, wall, ordinal, "split", "split"))
        if room_count >= 2:
            out.append(OpCandidate(slot_idx, room_id, floor, wall, ordinal, "remove", "remove"))
        return out

    def candidates(self) -> list[OpCandidate]:
        counts = self._room_window_counts()
        out: list[OpCandidate] = []
        for slot_idx, slot in enumerate(self.slots):
            room_count = counts.get(slot["room"], 0)
            for ordinal, win in enumerate(slot["windows"]):
                out.extend(self._window_candidates(slot_idx, slot, ordinal, win, room_count))
        return out

    def eligible_map(
        self,
        base_windows: list[dict[str, Any]],
    ) -> dict[tuple[str, int, int, int, str], OpCandidate]:
        valid = {(c.room, c.floor, c.wall, c.ordinal, c.action): c for c in self.candidates()}
        out: dict[tuple[str, int, int, int, str], OpCandidate] = {}
        for bw in base_windows:
            for action in OP_ACTIONS:
                key = (bw["room"], bw["floor"], bw["wall"], bw["ordinal"], action)
                if key in valid:
                    out[key] = valid[key]
        return out

    def apply(self, cand: OpCandidate) -> None:
        slot = self.slots[cand.slot_idx]
        win = slot["windows"][cand.ordinal]
        if cand.op == "remove":
            slot["windows"].pop(cand.ordinal)
        elif cand.op == "split":
            pair = self._split_pair(slot, win)
            if pair is None:
                raise ValueError("Invalid split candidate")
            slot["windows"][cand.ordinal : cand.ordinal + 1] = pair
        else:
            dx = float(cand.dx if cand.dx is not None else 0.0)
            slot["windows"][cand.ordinal] = {**win, "u": round(win["u"] + dx, 9)}
        _sort_windows(slot["windows"])


def _validate_scalar_fields(program: dict[str, Any]) -> None:
    checks = (
        ("style", STYLES),
        ("roof", ROOFS),
        ("material", MATERIALS),
        ("secondary", MATERIALS),
        ("finish", FINISHES),
        ("composition", COMPOSITIONS),
        ("rhythm", RHYTHMS),
        ("profile", PROFILES),
        ("order", ORDERS),
    )
    for field, allowed in checks:
        if program[field] not in allowed:
            raise ValueError(f"Invalid {field}: {program[field]}")
    if program["order"] == Preset.GABLE and program["roof"] != Preset.GABLE:
        raise ValueError("order=gable requires roof=gable")


def _validate_ops_list(ops: Any) -> None:
    if not isinstance(ops, list) or len(ops) > MAX_OPS:
        raise ValueError("Invalid ops list")
    shift_keys = {"room", "floor", "wall", "ordinal", "op", "dx"}
    plain_keys = {"room", "floor", "wall", "ordinal", "op"}
    for op in ops:
        kind = op.get("op")
        if kind == "shift":
            if set(op.keys()) != shift_keys or op["dx"] not in SHIFT_DX:
                raise ValueError(f"Invalid shift op: {op}")
        elif kind in ("split", "remove"):
            if set(op.keys()) != plain_keys:
                raise ValueError(f"Invalid op: {op}")
        else:
            raise ValueError(f"Unknown op: {op}")


def validate_dsl(program: dict[str, Any], graph: dict[str, Any] | None = None) -> None:
    if set(program.keys()) != set(DSL_FIELDS):
        raise ValueError(f"Expected exact 12 DSL keys, got {sorted(program.keys())}")
    _validate_scalar_fields(program)
    decor = program["decor"]
    if not isinstance(decor, list) or len(decor) > MAX_DECOR or len(set(decor)) != len(decor):
        raise ValueError("Invalid decor list")
    if any(code not in VALID_DECOR_SET for code in decor):
        raise ValueError("Disallowed decor code")
    _validate_ops_list(program["ops"])
    if graph is not None:
        if program["finish"] == "wings" and not graph_has_wings(graph):
            raise ValueError("finish=wings requires house wings")
        if not bands_valid_for_graph(program["bands"], graph, program["finish"]):
            raise ValueError("Invalid bands for graph/finish")
