"""Детерминированное разбиение семей целиком по протоколу gf#858."""

from collections import Counter, defaultdict
from random import Random

from genfacade.schema import Split
from tools.hybrid.fresh.pilot33 import families

PARTS = (Split.TRAIN, Split.VAL)


def verify(rows):
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Повтор id")
    parts = {part: [r for r in rows if r["split"] == part] for part in PARTS}
    if not all(parts.values()) or sum(map(len, parts.values())) != len(rows):
        raise ValueError("Ожидались две непустые части")
    stats = {k: families._overlap(parts, k) for k in ("shape", "plan", "coarse")}
    if stats["shape"]["shared"] or stats["plan"]["shared"]:
        raise ValueError("Пересечение семейств")
    stats["shape"]["min_group"] = min(Counter(r["shape"] for r in rows).values())
    return stats


def _loss(total, val):
    missing = sum((val[k] == 0) + (val[k] == n) for k, n in total.items())
    size = abs(5 * val.total() - total.total())
    gap = sum(abs(5 * val[k] - n) for k, n in total.items())
    return missing, size, gap


def assign(rows):
    groups = defaultdict(Counter)
    for r in rows:
        groups[r["shape"]][r["outline"], r["floors"]] += 1
    if len(groups) < 2:
        raise ValueError("Для разбиения нужны две семьи")
    total = sum(groups.values(), Counter())
    rng = Random(36001)  # noqa: S311 — воспроизводимая перестановка семей
    best = None
    selected = set()
    for _ in range(1024):
        order = sorted(groups)
        rng.shuffle(order)
        val = Counter()
        for i, shape in enumerate(order[:-1]):
            val.update(groups[shape])
            loss = _loss(total, val)
            if best is None or loss < best:
                best = loss
                selected = set(order[: i + 1])
    for r in rows:
        r["split"] = Split.VAL if r["shape"] in selected else Split.TRAIN
    return verify(rows)
