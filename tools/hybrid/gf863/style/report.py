"""Only locked predictions and house-clustered comparisons."""

import numpy

from tools.hybrid.gf862.core import inputs

from . import metrics
from .exam import OUT, read


def effects(groups, method):
    out = {name: {k: metrics.paired(v) for k, v in x.items()} for name, x in groups.items()}
    for name, x in groups.items():
        if name != method:
            out[method + "-" + name] = {
                k: metrics.paired(groups[method][k], v) for k, v in x.items()
            }
    return out


def probes(d, kind):
    y = d["y"]
    names = ["plain", "grl"]
    raw = {name: metrics.probe(y, d[name][kind]) for name in names}
    out = effects(raw, names[1])
    known = ~numpy.isin(y["form"], [1, 4])
    for name in names:
        pred = d[name][kind]["form"]
        out[name]["f1"] = metrics.f1(y["form"], pred)
        out[name]["known"] = float((numpy.array(y["form"]) == pred)[known].mean())
    return out


def ffd(d):
    result = {}
    rect = numpy.array(d["y"]["corners"])[::8] == 0
    for name in ["plain", "grl"]:
        z = numpy.array(d[name]["z"]).reshape(-1, 8, 16)
        pairs = [
            dict(
                same=metrics.ffd(z[rect, i], z[~rect, i]),
                other=metrics.ffd(z[rect, i], z[~rect, (i + 1) % 8]),
            )
            for i in range(8)
        ]
        result[name] = dict(
            rows=pairs,
            same=float(numpy.mean([r["same"] for r in pairs])),
            other=float(numpy.mean([r["other"] for r in pairs])),
        )
    return result


def summarize(samples):
    val = {k: numpy.mean([r["metrics"][k] for r in samples]) for k in ("geo", "valid", "full")}
    val.update({k: numpy.mean([r[k] for r in samples]) for k in ("canonical", "glass", "gap")})
    val["fgw"] = numpy.mean([r["distance"]["value"] for r in samples])
    val["instability"] = numpy.mean([abs(r["rotated"] - r["distance"]["value"]) for r in samples])
    return val


def transfer(houses):
    groups = {}
    for name in houses[0]["arms"]:
        rows = [summarize(h["arms"][name]["samples"]) for h in houses]
        groups[name] = {k: [r[k] for r in rows] for k in rows[0]}
    out = effects(groups, "z")
    for name in ("none", "glass", "changed"):
        deltas = []
        pairs = 0
        for h in houses:
            a, b = (h["arms"][k]["samples"] for k in ("z", name))
            v = [
                x["distance"]["value"] - y["distance"]["value"]
                for x, y in zip(a, b, strict=True)
                if x["metrics"]["valid"] and y["metrics"]["valid"]
            ]
            if v:
                deltas.append(float(numpy.mean(v)))
                pairs += len(v)
        out["z-" + name]["valid_pairs"] = dict(slots=pairs, estimate=metrics.paired(deltas))
    return out


def main():
    diag = read("diagnostics.json")
    probes_out = {k: probes(diag, k) for k in ("linear", "mlp")}
    hits = {k: metrics.retrieval(v) for k, v in diag["pairs"].items()}
    houses = [read(f"house{i:02}.json") for i in range(48)]
    inputs.store(
        OUT / "summary.json",
        dict(
            probes=probes_out,
            ffd=ffd(diag),
            retrieval=effects(hits, "blind"),
            transfer=transfer(houses),
        ),
    )


if __name__ == "__main__":
    main()
