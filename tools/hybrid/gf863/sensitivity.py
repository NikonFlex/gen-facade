"""Additional per-wall class raster and CPU contrasts from existing paired draws."""

import copy
import math

import numpy

from tools.hybrid.gf862.core import inputs

from .gallery.build import ROOT, read
from .metric.run import spearman_rho
from .style.metrics import paired


def mask(wall, height):
    out = numpy.zeros((4, 256, 256), dtype=bool)
    dx, dy = 256 / wall["length"], 256 / height
    for a in wall["windows"]:
        k = {"round": 1, "oval": 1, "arch": 2, "slope": 3}.get(a["shape"], 0)
        x, y = a["x"], a["y"]
        x0, x1 = max(0, math.floor(dx * x)), max(0, math.ceil(dx * (x + a["w"])))
        y0, y1 = max(0, math.floor(dy * y)), max(0, math.ceil(dy * (y + a["h"])))
        out[k, y0:y1, x0:x1] = True
    return out


def altered(walls, deltas):
    out = copy.deepcopy(walls)
    for d in deltas:
        hole = out[d["w"]]["windows"][d["o"]]
        hole["x"] += d.get("dx", 0)
        hole["y"] += d.get("dy", 0)
    return out


def raster(walls, variants):
    counts = numpy.zeros(len(variants), dtype=int)
    for i, w in enumerate(walls):
        height = max([3 * w["floors"]] + [a["y"] + a["h"] for a in w["windows"]])
        m = mask(w, height)
        for j, v in enumerate(variants):
            counts[j] += numpy.count_nonzero(m ^ mask(v[i], height))
    return counts.tolist()


def evaluate(walls, seq, levels, fgw):
    counts = raster(walls, seq)
    return dict(counts=counts, rho=spearman_rho(levels, counts), fgw=fgw)


def curves():
    orig = read("metric/raw")["houses"]
    rows = {}
    for h, c in zip(orig, read("metric/corrected_raw")["houses"], strict=True):
        if h["id"] != c["id"]:
            raise ValueError(h["id"])
        w = h["original_walls"]
        for k, r in c["families"].items():
            if r:
                seq = [altered(w, x["deltas"]) for x in r["points"]]
                levels = [x["level"] for x in r["points"]]
                rows.setdefault(k, {})[h["id"]] = evaluate(w, seq, levels, r["spearman"]["fgw"])
    rows["swap"] = {
        v["id"]: evaluate(v["walls"][0], v["walls"], v["levels"], v["spearman"]["fgw"])
        for v in read("stress")["swaps"]
    }
    return rows


def timing():
    rows = read("dpp/raw")["records"]
    out = {}
    for n in (3, 4, 8):
        v = {
            a: [
                1000 * x["seconds"]
                for x in sorted(rows, key=lambda y: y["index"])
                if x["budget"] == n and x["arm"] == a
            ]
            for a in ("dpp", "high_temp", "independent")
        }
        out[n] = {a: paired(v["dpp"], v[a]) for a in ("independent", "high_temp")}
    return out


def main():
    rows = curves()
    summary = {}
    for k, data in rows.items():
        a = [x["rho"] for x in data.values()]
        b = [x["fgw"] for x in data.values()]
        summary[k] = dict(classes=paired(a), gap=paired(b, a))
    inputs.store(ROOT / "sensitivity.json", dict(rows=rows, summary=summary, ms=timing()))


if __name__ == "__main__":
    main()
