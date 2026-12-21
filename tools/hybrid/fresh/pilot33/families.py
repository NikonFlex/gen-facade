"""Неизменяемое разбиение синтетики 3.3 по наружному контуру целого дома."""

import hashlib
import json
from collections import Counter
from collections.abc import Iterator
from enum import StrEnum

from genfacade.schema import Polygon, Sample, Split, signed_area

# Часть формата ключа и разбиения gf#855. Смена сетки меняет состав train и val.
_MICRONS = 1_000_000
_FINE = 1_000_000
_COARSE = 20
_FOLDS = 5
_FIELDS = ("shape", "plan", "coarse")
_Ring = list[tuple[int, int]]


class Form(StrEnum):
    RECTANGLE = "rectangle"
    L = "l"
    U = "u"
    PROJECTION = "projection"  # Т, пристройка и эркер могут иметь один наружный контур.


def _outline(sample: Sample) -> Polygon:
    if sample.plan is None:
        raise ValueError("Для разбиения по семейству нужен план дома")
    return sample.plan.outline


def form(sample: Sample) -> Form:
    """У П два соседних входящих угла, у выступа между ними две вершины."""
    ring = _outline(sample)
    area = signed_area(ring)
    turns = []
    for i, (x, y) in enumerate(ring):
        ax, ay = ring[i - 1]
        bx, by = ring[(i + 1) % len(ring)]
        if ((x - ax) * (by - y) - (y - ay) * (bx - x)) * area < 0:
            turns.append(i)
    match len(ring), turns:
        case 4, []:
            return Form.RECTANGLE
        case 6, [_]:
            return Form.L
        case 8, [a, b] if b - a in (1, 7):
            return Form.U
        case 8, [a, b] if b - a in (3, 5):
            return Form.PROJECTION
        case _:
            raise ValueError("Контур вне набора ортогональных форм пилота")


def _variants(ring: _Ring) -> Iterator[_Ring]:
    for _ in range(4):
        yield ring
        yield [(-x, y) for x, y in ring]
        ring = [(-y, x) for x, y in ring]


def _canonical(ring: _Ring, precision: int, span: int) -> str:
    """Как wave32.shapeKey, с целочисленным округлением вверх при точной половине."""
    x0 = min(x for x, _ in ring)
    y0 = min(y for _, y in ring)

    def grid(delta: int) -> int:
        return (2 * precision * delta + span) // (2 * span)

    # В 3.2 сравнивались компактные JSON-строки лексикографически.
    pairs = [f"[{grid(x - x0)},{grid(y - y0)}]" for x, y in ring]
    return min("[" + ",".join(order[i:] + order[:i]) + "]"
               for order in (pairs, pairs[::-1]) for i in range(len(order)))


def _digest(ring: _Ring, precision: int, span: int) -> str:
    text = min(_canonical(v, precision, span) for v in _variants(ring))
    return hashlib.sha256(json.dumps(text).encode()).hexdigest()


def keys(sample: Sample) -> dict[str, str]:
    """Метрический контур и две сетки подобия без проёмов, перегородок и оси входа."""
    ring = [(round(x * _MICRONS), round(y * _MICRONS)) for x, y in _outline(sample)]
    xs, ys = zip(*ring, strict=True)
    width, depth = max(xs) - min(xs), max(ys) - min(ys)
    if min(width, depth) <= 0:
        raise ValueError("Вырожденный контур дома")
    span = max(width, depth)
    return {"shape": _digest(ring, _FINE, span), "plan": _digest(ring, 1, 1),
            "coarse": _digest(ring, _COARSE, span)}


def split(shape: str) -> Split:
    """Один из пяти остатков полного SHA-256 семейства отведён для валидации."""
    return Split.VAL if int(shape, 16) % _FOLDS == 0 else Split.TRAIN


def _overlap(parts: dict[Split, list[dict]], key: str) -> dict:
    train = Counter(r[key] for r in parts[Split.TRAIN])
    val = Counter(r[key] for r in parts[Split.VAL])
    sizes = train + val
    shared = train.keys() & val.keys()
    return {"distinct": len(sizes), "repeated": sum(n > 1 for n in sizes.values()),
            "max_group": max(sizes.values(), default=0), "train": len(train), "val": len(val),
            "shared": len(shared), "val_seen": sum(val[k] for k in shared)}


def _summary(rows: list[dict], field: str) -> dict:
    parts: dict[Split, list[dict]] = {s: [] for s in Split}
    for row in rows:
        parts[Split(row[field])].append(row)
    counts = {s.value: len(group) for s, group in parts.items()}
    forms = {}
    for part in (Split.TRAIN, Split.VAL):
        totals = Counter(Form(r["form"]) for r in parts[part])
        forms[part.value] = {f.value: totals[f] for f in Form}
    gap = None
    if counts[Split.TRAIN] and counts[Split.VAL]:
        gap = max(abs(forms[Split.TRAIN][f] / counts[Split.TRAIN]
                      - forms[Split.VAL][f] / counts[Split.VAL]) for f in Form)
    return {"counts": counts, "forms": forms, "max_form_gap": gap,
            "keys": {key: _overlap(parts, key) for key in _FIELDS}}


def report(rows: list[dict]) -> dict:
    """Сравнение на одних принятых домах. Проверка split обнаружит и перенос всей семьи."""
    return {"current": _summary(rows, "split"), "original": _summary(rows, "original_split"),
            "changed": sum(r["split"] != r["original_split"] for r in rows),
            "wrong_split": sum(Split(r["split"]) is not split(r["shape"]) for r in rows)}
