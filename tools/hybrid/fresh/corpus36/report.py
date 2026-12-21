"""Подсчёт на уровне домов, проёмов и точек измерения, gf#858."""

from collections import Counter

from genfacade.schema import EPS
from tools.hybrid.fresh.corpus33.release import read
from tools.hybrid.fresh.corpus36.split import PARTS


def coverage(rows):
    counts = {
        k: Counter(r[k] for r in rows)
        for k in ("style", "floors", "outline", "roof", "material", "garden", "plot", "neighbours")
    }
    combos = Counter((r["outline"], r["floors"]) for r in rows)
    return {
        "houses": len(rows),
        "garages": sum(bool(r["garage"]) for r in rows),
        "pairs": {
            p: [combos[p, f] for f in (1, 2)]
            for p in sorted({"bar", "wing", "court"} | set(counts["outline"]))
        },
        "details": Counter(n for r in rows for n in r["applied"]),
        **counts,
    }


def cost(rows, changes):
    windows = [w for c in changes for w in c["windows"]]
    return {
        "windows": len(windows),
        "max_m": {
            k: max(abs(w[k]) for w in windows) for k in ("center", "width", "sill", "height")
        },
        "shift_gt_25cm": {
            k: sum(abs(w[k]) > 0.25 + EPS for w in windows)
            for k in ("center", "width", "sill", "height")
        },
        "pairs": sum(r["pairs"] for r in rows),
        "lost": sum(r["lost"] for r in rows),
        "details_added": sum(len(c["added"]) for c in changes),
        "details_lost": sum(len(c["removed"]) for c in changes),
        "changed_decor": sum(bool(c["removed"] or c["added"]) for c in changes),
        "width_reserve": Counter(str(c["reserve"]) for c in changes),
    }


def lighting(rows):
    lights = [r["light"] for r in rows]
    return {
        "up": sum(v["after"] > v["before"] + EPS for v in lights),
        "down": sum(v["after"] < v["before"] - EPS for v in lights),
        "points": sum(v["points"] for v in lights),
        "darker": sum(v["lower"] for v in lights),
        "worst_fraction": max(1 - v["after"] / v["before"] for v in lights if v["before"]),
        "rays_up": sum(v["raysAfter"] > v["raysBefore"] for v in lights),
        "rays_down": sum(v["raysAfter"] < v["raysBefore"] for v in lights),
    }


def summary(site, inputs, rows):
    stats = read(site / "measured.json")
    groups = {part: [r for r in rows if r["split"] == part] for part in PARTS}
    folders = [site / "houses" / r["id"] for r in rows]
    labels = [read(f / "labels.json") for f in folders]
    modes = [m for label in labels for m in label["modes"].values()]
    return stats | {
        "input": coverage(inputs),
        "accepted": coverage(rows),
        "parts": {p: coverage(v) for p, v in groups.items()},
        "changes": cost(rows, [read(f / "changes.json") for f in folders]),
        "light": lighting(rows),
        "claims": {
            k: sum(r["text"][k] for r in rows)
            for k in ("claims", "parser_checked", "parser_unverified")
        },
        "projection": {
            "openings": sum(c["openings"] for c in labels),
            "given": sum(c["modes"]["with_openings"]["given"] for c in labels),
            "derived_per_mode": Counter(x for c in labels for x in c["modes"]["blind"]["derived"]),
            "max_m": {k: max(m[k] for m in modes) for k in ("opening_m", "zone_m")},
            "roof_m": {r["id"]: r["roof_error_m"] for r in rows if r["roof_error_m"] > EPS},
            "accent_m": max(c["accent_m"] for c in labels),
            "accent_above_m2": sum(c["accent_above_m2"] for c in labels),
        },
    }
