"""Разбиение по связанным контурам и диагностика входов двух моделей, gf#859."""

import hashlib
import json
from collections import Counter, defaultdict
from itertools import product
from statistics import median

from genfacade.datasets import store
from genfacade.schema import Mode, Source, Split
from genfacade.train import fit, step1_records, tokens
from tools.hybrid.fresh.corpus36 import split
from tools.hybrid.fresh.pilot33 import families

PARTS = split.PARTS
_NEAR = 0.05  # Порог протокола docs/hybrid/gf37/split.md
_FIELDS = ("shape", "plan", "coarse")


def _groups(rows):
    """Связи внутри каждого ключа достаточно провести через первого представителя."""
    links = {r["id"]: set() for r in rows}
    if len(links) != len(rows):
        raise ValueError("Повтор id")
    first = {}
    for r in rows:
        key = r["id"]
        for field in _FIELDS:
            peer = first.setdefault((field, r[field]), key)
            links[key].add(peer)
            links[peer].add(key)
    while links:
        start, todo = links.popitem()
        group = {start}
        while todo:
            peer = todo.pop()
            if peer in links:
                group.add(peer)
                todo.update(links.pop(peer))
        yield group


def verify(rows):
    stats = split.verify(rows)
    if stats["coarse"]["shared"]:
        raise ValueError("Пересечение coarse")
    components = {k: min(g) for g in _groups(rows) for k in g}
    parts = {
        p: [dict(component=components[r["id"]]) for r in rows if r["split"] == p] for p in PARTS
    }
    stats["component"] = families._overlap(parts, "component")
    by_type = defaultdict(Counter)
    for r in rows:
        by_type[r["outline"]][components[r["id"]]] += 1
    stats["component_sizes"] = {
        o: sorted(c.values(), reverse=True) for o, c in sorted(by_type.items())
    }
    stats["counts"] = {
        p: {
            o: [
                sum(r["split"] == p and r["outline"] == o and r["floors"] == f for r in rows)
                for f in (1, 2)
            ]
            for o in stats["component_sizes"]
        }
        for p in PARTS
    }
    return stats


def _advance(states, group, total, closed):
    """Открытые ячейки храним в ключе, завершённые оплачиваем один раз."""
    names, counts = group
    out = {}
    for (n, active), (missing, gap, chosen) in states.items():
        for take in (False, True):
            val = Counter(dict(active))
            if take:
                val.update(counts)
            lack = sum(val[k] in (0, total[k]) for k in closed)
            delta = sum(abs(5 * val[k] - total[k]) for k in closed)
            for k in closed:
                val.pop(k, None)
            state = n + take * len(names), tuple(sorted(val.items()))
            ids = tuple(sorted(chosen + names)) if take else chosen
            score = missing + lack, gap + delta, ids
            out[state] = min(score, out.get(state, score))
    return out


def _select(rows, ranks):
    cells = {r["id"]: (r["outline"], r["floors"]) for r in rows}
    total = Counter(cells.values())
    remaining = total.copy()
    groups = []
    for group in _groups(rows):
        names = tuple(sorted(ranks[k] for k in group))
        counts = Counter(cells[k] for k in group)
        groups.append((names, counts))
    if len(groups) < 2:
        raise ValueError("Для разбиения нужны две компоненты")
    states = {(0, ()): (0, 0, ())}
    for group in sorted(groups, key=lambda g: (sorted(g[1]), g[0])):
        remaining.subtract(group[1])
        closed = [k for k in group[1] if remaining[k] == 0]
        states = _advance(states, group, total, closed)
    return min(
        (lack, abs(5 * n - len(rows)), gap, chosen)
        for (n, _), (lack, gap, chosen) in states.items()
        if 0 < n < len(rows)
    )[-1]


def assign(rows):
    ranks = {r["id"]: hashlib.sha256(r["id"].encode()).digest() for r in rows}
    chosen = set(_select(rows, ranks))
    for r in rows:
        r["split"] = Split.VAL if ranks[r["id"]] in chosen else Split.TRAIN
    return verify(rows)


def _normalize(points):
    xs, ys = zip(*points, strict=True)
    x0, y0 = min(xs), min(ys)
    span = max(max(xs) - x0, max(ys) - y0)
    return [((x - x0) / span, (y - y0) / span) for x, y in points]


def _orders(points):
    for variant in families._variants(points):
        ring = _normalize(variant)
        for order in (ring, ring[::-1]):
            for i in range(len(order)):
                yield order[i:] + order[:i]


def _distance(left, right):
    if len(left) != len(right):
        return None
    target = _normalize(left)
    return min(
        max(max(abs(x - u), abs(y - v)) for (x, y), (u, v) in zip(target, order, strict=True))
        for order in _orders(right)
    )


def _edit(left, right):
    previous = list(range(len(right) + 1))
    for i, a in enumerate(left, 1):
        row = [i]
        for j, b in enumerate(right, 1):
            row.append(min(row[-1] + 1, previous[j] + 1, previous[j - 1] + (a != b)))
        previous = row
    return previous[-1] / max(len(left), len(right), 1)


def _near(train, val, distance):
    pairs = {}
    for key, query in sorted(val.items()):
        best = min(
            ((d, k) for k, item in train.items() if (d := distance(query, item)) is not None),
            default=None,
        )
        if best:
            pairs[key] = {"distance": best[0], "train": best[1]}
    values = [p["distance"] for p in pairs.values()]
    return {
        "threshold": _NEAR,
        "near": sum(d <= _NEAR + 1e-12 for d in values),
        "unmatched": sorted(val.keys() - pairs.keys()),
        "median": median(values) if values else None,
        "pairs": pairs,
    }


def _summary(parts, prompts=None):
    grouped = {
        p: [dict(input=x, answer=y) for x, y in group.values()] for p, group in parts.items()
    }
    result = {
        "input": families._overlap(grouped, "input"),
        "answer": families._overlap(grouped, "answer"),
    }
    if prompts is None:
        prompts = {p: {k: x for k, (x, _) in parts[p].items()} for p in PARTS}
    else:
        norm = {p: [dict(prompt=x) for x in group.values()] for p, group in prompts.items()}
        result["prompt"] = families._overlap(norm, "prompt")
    return result | {"near": _near(prompts[Split.TRAIN], prompts[Split.VAL], _edit)}


def _texts(site, expected):
    chats, prompts = {}, {}
    for part in PARTS:
        chats[part], prompts[part] = {}, {}
        for line in (site / "step1" / f"{part}.jsonl").read_text().splitlines():
            record = json.loads(line)
            key, messages = record["id"], record["messages"]
            if key in chats[part] or expected.get(key) != part:
                raise ValueError(f"{key} · часть или повтор шага 1")
            prefix = tuple((m["role"], m["content"]) for m in messages[:-1])
            chats[part][key] = prefix, messages[-1]["content"]
            prompts[part][key] = tuple(step1_records.normalize_prompt(prefix[-1][1]).split())
    if sum(map(len, chats.values())) != len(expected):
        raise ValueError("Пропуск шага 1")
    return _summary(chats, prompts)


def _prefixes(site, expected, cfg):
    paths = cfg.data.paths.model_copy(update={"samples_dir": site})
    isolated = cfg.model_copy(update={"data": cfg.data.model_copy(update={"paths": paths})})
    loaded = fit.load(Source.SYNTHETIC, isolated)
    parts = {m: {p: {} for p in PARTS} for m in Mode}
    for part, batch in loaded.parts.items():
        for seq, pos, key, mode in zip(*batch, strict=True):
            if part not in PARTS or expected.get(key) != part or key in parts[mode][part]:
                raise ValueError(f"{key} · часть или повтор шага 4")
            if loaded.words[seq[pos]] != tokens.Mark.ANSWER:
                raise ValueError(f"{key} · граница ответа")
            parts[mode][part][key] = tuple(seq[: pos + 1].tolist()), tuple(seq[pos + 1 :].tolist())
    if any(sum(map(len, batches.values())) != len(expected) for batches in parts.values()):
        raise ValueError("Пропуск шага 4")
    return {m: _summary(parts[m]) for m in Mode}


def audit(site, rows, cfg):
    expected = {r["id"]: r["split"] for r in rows}
    forms = defaultdict(dict)
    for r in rows:
        sample = store.read(site, Source.SYNTHETIC, r["id"])
        if (
            sample.id != r["id"]
            or sample.split != r["split"]
            or sample.plan is None
            or not families.keys(sample).items() <= r.items()
        ):
            raise ValueError(f"{r['id']} · рассогласование Sample и семейства")
        forms[sample.split][sample.id] = [
            (round(x * families._MICRONS), round(y * families._MICRONS))
            for x, y in sample.plan.outline
        ]
    return {
        "outline": _near(forms[Split.TRAIN], forms[Split.VAL], _distance),
        "step1": _texts(site, expected),
        "step4": _prefixes(site, expected, cfg),
    }


def _pair(rows, points):
    groups = list(_groups(rows))
    options = []
    levels = [[r for r in rows if r["floors"] == f] for f in (1, 2)]
    for a, b in product(*levels):
        ids = {a["id"], b["id"]}
        if any(group & ids and group - ids for group in groups):
            continue
        kept = Counter(
            r["floors"]
            for r in rows
            if r["id"] not in ids
            and all(_distance(points[r["id"]], points[k]) > _NEAR + 1e-12 for k in ids)
        )
        ranks = sorted(hashlib.sha256(k.encode()).digest() for k in ids)
        score = -min(kept[1], kept[2]), a["scheme"] == b["scheme"], -kept.total(), ranks
        options.append((score, ids))
    if not options:
        raise ValueError("Нет проверочной пары из целых семейств")
    return min(options)[1]


def balanced(rows, points):
    """Одна проверочная пара на форму, с учётом будущего исключения соседей."""
    chosen = set()
    for kind in sorted({r["outline"] for r in rows}):
        chosen.update(_pair([r for r in rows if r["outline"] == kind], points))
    for row in rows:
        row["split"] = Split.VAL if row["id"] in chosen else Split.TRAIN
    return verify(rows)
