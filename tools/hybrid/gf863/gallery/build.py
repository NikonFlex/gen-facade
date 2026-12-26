"""Only public per-house drawings, indicators and offline documents."""

import json
import re
import shutil
import zipfile
from pathlib import Path

import numpy
from markdown_it import MarkdownIt

from tools.hybrid.gf862.gallery.build import compact

ROOT = Path("outputs/gf863")
DOC = Path("docs/hybrid/gf863")
WEB = ROOT / "gallery"
SRC = Path(__file__).parent
FILES = ("index.html", "app.js", "style.css")


def read(file):
    return json.loads((ROOT / (file + ".json")).read_text())


def zip_site(path):
    with zipfile.ZipFile(path / "GF863.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for name in (*FILES, "lab.js", "results.html", "protocol.html"):
            src = path / name
            if src.is_symlink() or not src.is_file():
                continue
            data = src.read_bytes()
            if name == "index.html":
                data = re.sub(rb'<a id="download"[^>]+>[^<]+</a>', b"", data)
            z.writestr(name, data)


def rate_difference(a, b):
    v = numpy.array(
        [r["accepted_recovered"] - s["accepted_recovered"] for r, s in zip(a, b, strict=True)]
    )
    den = numpy.array([r["attempts"] for r in a])
    ids = numpy.random.default_rng(863).integers(len(v), size=(10000, len(v)))
    n = den[ids].sum(1)
    lo, hi = numpy.quantile(v[ids].sum(1)[n > 0] / n[n > 0], [0.025, 0.975])
    return dict(mean=v.sum() / den.sum(), lo=lo, hi=hi)


def metric():
    data = []
    orders = read("metric/orig_replay_deltas")["houses"]
    for h, o in zip(read("metric/raw")["houses"], orders, strict=True):
        if not (h["id"] == o["id"]):
            raise ValueError("Mismatched house IDs")
        points = h["deletion"]["points"]
        data.append(
            dict(
                id=h["id"],
                source=h["source"],
                walls=h["original_walls"],
                order=o["deletion_order"],
                curve=[
                    [p["dropped"], p["metrics"]["fgw"], p["metrics"]["svd_raw"]] for p in points
                ],
            )
        )
    groups = read("metric/corrected_summary")["all_real"]["families"]
    return dict(
        houses=data,
        groups=groups,
        swap=read("stress")["rho"],
        classes=read("sensitivity")["summary"],
    )


def plans(split):
    data = []
    for p in read("../gf862/data/" + split):
        w = p["walls"]
        rows = list(range(len(w))) + [i for i, a in enumerate(w) for _ in a["spans"]]
        data.append(
            dict(
                id=p["id"],
                floors=p["floors"],
                ring=p["ring"],
                owners=rows,
                lengths=[a["length"] for a in w],
                doors=[a["doors"] for a in w],
            )
        )
    return data


def style():
    cases = []
    refs = read("style/panel")["refs"]
    for i, plan in enumerate(plans("exam")):
        r = read(f"style/house{i:02}")
        if not (r["id"] == plan["id"]):
            raise ValueError("Mismatched house IDs")
        ref = refs[r["ref"]]
        arms = {
            name: [
                dict(compact(s), distance=s["distance"]["value"], glass=s["glass"])
                for s in a["samples"]
            ]
            for name, a in r["arms"].items()
        }
        cases.append(
            dict(
                plan=plan,
                arms=arms,
                ref=ref["id"],
                walls=ref["walls"],
                ring=ref["ring"],
                other=refs[r["other"]]["id"],
            )
        )
    return dict(cases=cases, stats=read("style/summary"))


def dpp(panel):
    cases = {}
    for rec in read("dpp/raw")["records"]:
        i = rec["index"]
        if not (rec["id"] == panel[i]["id"]):
            raise ValueError("Mismatched house IDs")
        key = f"{i}-{rec['budget']}"
        cases.setdefault(key, {})[rec["arm"]] = dict(
            samples=list(map(compact, rec["samples"])), portfolio=rec["portfolio"]
        )
    return dict(cases=cases, stats=read("dpp/summary")["means"], fgw=read("distances/summary"))


def repairs(panel):
    cases = []
    zero = read("zero/raw")["houses"]
    for h, z in zip(read("cegar/raw")["houses"], zero, strict=True):
        i = h["index"]
        if not (h["id"] == z["id"] == panel[i]["id"]):
            raise ValueError("Mismatched house IDs")
        for k in h["ids"]:
            parent = compact(h["parents"][k])
            arms = {}
            for name, a in (h["arms"] | z["arms"]).items():
                e = next(row for row in a["edits"] if row["index"] == k)
                arms[name] = dict(compact(e["child"]), duplicate=e["duplicate"])
            cases.append(dict(i=i, k=k, parent=parent, arms=arms, mask=e["mask"]))
    summary = read("cegar/summary")["arms"]
    summary["pure_zero"] = read("zero/summary")["pure_zero"]
    stats = {
        k: dict(r["counts"], diff=rate_difference(r["rows"], summary["blind"]["rows"]))
        for k, r in summary.items()
    }
    return dict(cases=cases, stats=stats)


def documents():
    for name in ("results", "protocol"):
        path = DOC / (name + ".md")
        if not path.is_file():
            raise FileNotFoundError(path)
        html = MarkdownIt("commonmark", {"html": False}).enable("table").render(path.read_text())
        (WEB / (name + ".html")).write_text(
            '<!doctype html><html lang="ru"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<link rel="stylesheet" href="style.css"><title>GF863 · Исследование</title>'
            '<article><a href="index.html">← В лабораторию</a>' + html + "</article></html>"
        )


def main():
    WEB.mkdir(exist_ok=True)
    for name in FILES:
        shutil.copyfile(SRC / name, WEB / name)
    panel = plans("resval")
    data = dict(metric=metric(), style=style(), plans=panel, dpp=dpp(panel), repair=repairs(panel))
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    (WEB / "lab.js").write_text("window.lab=" + payload + ";")
    documents()
    zip_site(WEB)


if __name__ == "__main__":
    main()
