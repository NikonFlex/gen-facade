"""Reusable FGW solver with numerical certificates and explicit cycle quotient."""

import itertools
import json
from pathlib import Path

import numpy

from tools.hybrid.gf862.core import inputs

from .metric import fgw
from .style.metrics import paired

ROOT = Path("outputs/gf863")
ARMS = ("independent", "high_temp", "dpp")


def key(wall):
    holes = tuple(
        (a["x"], a["y"], a["w"], a["h"], a["floor"], a["shape"], a.get("use", ""))
        for a in wall["windows"]
    )
    return wall["length"], wall["floors"], holes


def canonical(walls):
    return min((walls[k:] + walls[:k] for k in range(len(walls))), key=lambda a: tuple(map(key, a)))


def diagonal(graph):
    # The exact identity coupling certifies the optimum by nonnegativity.
    cost = fgw._feature_cost_matrix(graph, graph)
    if numpy.any(numpy.diag(cost)) or not numpy.isclose(graph.masses.sum(), 1):
        raise ValueError("Invalid diagonal coupling")
    return 0.0


def invariant(a, b):
    x, y = canonical(a), canonical(b)
    k, j = tuple(map(key, x)), tuple(map(key, y))
    if k == j:
        return diagonal(fgw.build_graph(x))
    return fgw.distance(x, y) if k < j else fgw.distance(y, x)


class Witness:
    """One npz member per pair. Interpret as p,q,Ca,Cb,M,Pi in row-major order."""

    def __init__(self):
        self.payload = {}

    def compare(self, a, b):
        g, h = fgw.build_graph(a), fgw.build_graph(b)
        mat = fgw._feature_cost_matrix(g, h)
        p, q = g.masses, h.masses
        x, y = g.cost_struct, h.cost_struct
        best = None
        for frac in fgw._cyclic_shift_candidates(g, h):
            start = fgw._init_coupling(g, h, mat, frac)
            result = fgw._solve_from_init(start, mat, x, y, p, q, fgw.FGW_ALPHA)
            if best is None or result[0] < best[0]:
                best = result
        value, lin, quad, t = best
        err = max(abs(t.sum(0) - q).max(), abs(t.sum(1) - p).max(), -t.min())
        if err > 1e-9 or not numpy.isfinite(value):
            raise ValueError("Invalid coupling")
        code = str(len(self.payload))
        self.payload[code] = numpy.concatenate([v.flatten() for v in (p, q, x, y, mat, t)])
        return dict(
            value=value, linear=lin, quad=quad, error=float(err), key=code, n=len(p), m=len(q)
        )

    def dump(self, path):
        numpy.savez_compressed(path, **self.payload)


def pair_row(row, store):
    samples = row["samples"]
    pairs = []
    for i, j in itertools.combinations(range(len(samples)), 2):
        a, b = samples[i], samples[j]
        score = store.compare(a["walls"], b["walls"])
        pairs.append(dict(i=i, j=j, full=a["metrics"]["full"] and b["metrics"]["full"], **score))
    full = [x["value"] for x in pairs if x["full"]]
    return dict(
        id=row["id"],
        arm=row["arm"],
        budget=row["budget"],
        pairs=pairs,
        all=float(numpy.mean([x["value"] for x in pairs])),
        full=float(numpy.mean(full)) if full else None,
    )


def aggregate(rows):
    results = {}
    for n in (3, 4, 8):
        series = {a: {x["id"]: x for x in rows if x["arm"] == a and x["budget"] == n} for a in ARMS}
        if any(len(x) != 48 for x in series.values()):
            raise ValueError("Wrong arm or size")
        estimates = {}
        for field in ("all", "full"):
            by_arm = {
                a: {k: x[field] for k, x in v.items() if x[field] is not None}
                for a, v in series.items()
            }
            block = {a: paired(list(v.values())) for a, v in by_arm.items()}
            for a in ARMS[:2]:
                ids = sorted(by_arm[a].keys() & by_arm["dpp"].keys())
                block["dpp-" + a] = paired([by_arm["dpp"][i] - by_arm[a][i] for i in ids])
            estimates[field] = block
        results[n] = estimates
    return results


def main():
    out = ROOT / "distances"
    out.mkdir(exist_ok=True)
    records = json.loads((ROOT / "dpp/raw.json").read_text())["records"]
    rows = []
    for i in range(0, len(records), 24):
        name = out / f"part{i:03}"
        file = name.with_suffix(".json")
        if not file.exists():
            store = Witness()
            batch = [pair_row(x, store) for x in records[i : i + 24]]
            store.dump(name.with_suffix(".npz"))
            inputs.store(file, batch)
        rows += json.loads(file.read_text())
        print(len(rows), flush=True)
    inputs.store(out / "summary.json", aggregate(rows))


if __name__ == "__main__":
    main()
