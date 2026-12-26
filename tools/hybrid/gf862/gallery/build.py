"""Static interactive lab, containing only drawings and public study summaries."""

import json
import re
import shutil
import zipfile
from pathlib import Path

from markdown_it import MarkdownIt

ROOT = Path("outputs/gf862")
DOC = Path("docs/hybrid/gf862")
WEB = ROOT / "gallery"
SRC = Path(__file__).parent
KEYS = ("x", "y", "w", "h", "shape", "floor", "row")
WINDOWS = ("multi", "box", "single", "ar")


def read(path):
    return json.loads((ROOT / path).read_text())


def archive(root):
    with zipfile.ZipFile(root / "GF862.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(root.rglob("*")):
            if (
                f.is_symlink()
                or not f.is_file()
                or f.suffix not in (".html", ".js", ".css", ".svg", ".json")
            ):
                continue
            data = f.read_bytes()
            if f.name == "index.html":
                data = re.sub(rb'<a id="download"[^>]+>[^<]+</a>', b"", data)
            z.writestr(str(f.relative_to(root)), data)


def compact(t):
    m = t["metrics"]
    walls = [
        [w["spacing_mm"], w["belt"], [[a[k] for k in KEYS] for a in w["windows"]]]
        for w in t["walls"]
    ]
    return dict(
        walls=walls,
        full=m["full"],
        valid=m["valid"],
        beyond=m["beyond"],
        err=list(dict.fromkeys(e["code"] for e in m["errors"])),
        failed=sorted({r for e in m["errors"] for r in e["rows"]}),
    )


def interventions(folder, i):
    folder = "extra/natural" if folder == "real" else f"raw/{folder}"
    data = read(f"{folder}/{i:03}.json")
    out = {}
    for j in data["ids"]:
        row = dict(parent=compact(data["parents"][j]))
        for arm, raw in data["arms"].items():
            e = next(e for e in raw["edits"] if e["index"] == j)
            row[arm] = dict(
                compact(e["child"]),
                duplicate=e["duplicate"],
                mask=e["mask"],
                wallsChanged=e["changedWalls"],
                axesChanged=e["changedAxes"],
            )
        out[j] = row
    return out


def script(path, target, data):
    path.write_text(
        target
        + "="
        + json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        + ";"
    )


def plans(panel):
    base = panel == "exam"
    source = read(f"data/{panel}.json")
    idx = []
    for i, p in enumerate(source):
        meta = {k: p[k] for k in ("id", "form", "floors")}
        rec = dict(
            ring=p["ring"],
            lengths=[w["length"] for w in p["walls"]],
            doors=[w["doors"] for w in p["walls"]],
        )
        rec["owner"] = list(range(len(p["walls"]))) + [
            j for j, w in enumerate(p["walls"]) for _ in w["spans"]
        ]
        for name in WINDOWS if base else ("before", "rest", "box", "single", "ar"):
            root = "raw" if base or name in ("before", "rest") else "extra"
            arm = read(f"{root}/{name}/{i:03}.json")
            if arm["id"] != p["id"]:
                raise ValueError("ID mismatch")
            rec[name] = [compact(t) for t in arm["samples"]]
            meta[name] = arm["portfolio"]
        for folder in ("natural", "injected") if base else ("real",):
            rec[folder] = interventions(folder, i)
            meta[folder] = list(rec[folder])
        script(WEB / f"{panel}{i}.js", f'window.plates["{panel}{i}"]', rec)
        idx.append(meta)
    return idx


def numeric():
    s = read("summary.json")
    mini = {k: v["means"] for k, v in s["data"].items()}
    for name in ("injected", "natural"):
        mini[name] = {k: v["counts"] for k, v in s[name]["data"].items()}
    extra = read("extra/summary.json")
    mini["transfer"] = extra["means"]
    mini["real"] = {k: v["counts"] for k, v in extra["repair"]["data"].items()}
    mini["diff"] = s["effects"]
    return mini


def physics():
    s = read("physics/summary.json")
    values = []
    for row in read("physics/raw.json")["slotRows"]:
        luz = [row["evalByScenario"][k]["light"] for k in ("base", "mid", "high")]
        values.append(
            dict(
                id=f"{row['house']} / {row['brief']} · {row['slot']}",
                lux=luz,
                status=row["intervals"]["livingBrief"]["status"],
            )
        )
    return dict(slots=values, stats=s)


def sketch(obj):
    walls = []
    for wall in obj["geom"]["walls"]:
        holes = [[o["x_m"], o["y_m"], o["w_m"], o["h_m"], o["cls"]] for o in wall["openings"]]
        walls.append([wall["length_m"], wall["height_m"], holes])
    return walls


def selections():
    audit = read("critic/audit/eval_audit_816.json")
    candidates = {(x["house_id"], x["index"]): x for x in audit["candidates"]}
    local = read("local/raw.json")
    global_pools = read("critic/strict_fixed.json")["houses"]
    indices = []
    for i, base in enumerate(audit["bases"]):
        hid = base["house_id"]
        item = dict(id=hid, base=sketch(base))
        for name, source in (("local", local["pools"]), ("global", global_pools)):
            if source[i]["house_id"] != hid:
                raise ValueError(hid)
            values = {}
            for arm, raw in source[i]["selectors"].items():
                picked = raw["picked"]
                values[arm] = (
                    dict(picked, sketch=sketch(candidates[hid, picked["index"]]))
                    if picked
                    else None
                )
            item[name] = values
        indices.append(item)
    return dict(
        cases=indices,
        heads=local["metrics"],
        scores={
            k: {j: x[j] for j in ("auc", "count", "wins", "located")}
            for k, x in local["families"].items()
        },
    )


def report():
    md = MarkdownIt("commonmark").enable("table")
    for name in (
        "results",
        "protocol",
        "generation",
        "evaluation",
        "inputs",
        "verifier",
        "morphology",
        "local",
        "transfer",
    ):
        if not (DOC / f"{name}.md").exists():
            continue
        body = md.render((DOC / f"{name}.md").read_text())
        body = re.sub(r'href="([a-z]+)\.md"', r'href="\1.html"', body)
        body = body.replace(
            'href="https://nikusya-vps--8861.getbb.app/gf862/"', 'href="index.html"'
        )
        body = body.replace(
            'href="../../tasks/gf-0862.md"',
            'href="https://github.com/NikonFlex/gen-facade/issues/862"',
        )
        html = (
            '<!doctype html><html lang="ru"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<title>Исследование 862</title><link rel="stylesheet" href="style.css">'
            '<main class="report"><a href="index.html">← Витрина</a>' + body + "</main></html>"
        )
        (WEB / f"{name}.html").write_text(html)


def main():
    WEB.mkdir(exist_ok=True)
    for name in ("index.html", "style.css", "app.js"):
        shutil.copyfile(SRC / name, WEB / name)
    photos = sorted((ROOT / "grid/svg").glob("*.svg"))
    for svg in [*photos, ROOT / "critic/strict_compare.svg"]:
        shutil.copyfile(svg, WEB / svg.name)
    corpus = read("parser/replay/raw.json")
    data = dict(
        exam=plans("exam"),
        resval=plans("resval"),
        stats=numeric(),
        physics=physics(),
        scoped=read("parser/scoped.json"),
        override=read("overrides/summary.json"),
        critic=selections(),
        photos=[p.stem for p in photos],
        parser=corpus,
        grid=read("grid/summary.json"),
        judge=read("critic/strict_fixed.json")["summary"],
        families=read("critic/summary.json")["family_eval"],
    )
    script(WEB / "lab.js", "window.lab", data)
    report()
    archive(WEB)


if __name__ == "__main__":
    main()
