"""Сводки второго цикла из сохранённых счётчиков и проб."""
import importlib.util
import json
from pathlib import Path

OUT = Path("outputs/night")


def exam():
    src = Path("../gf-exam/tools/hybrid/gf40/exam_stats.py")
    spec = importlib.util.spec_from_file_location("exam_stats", src)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.summarize


def intervals():
    summarize = exam()
    rows = json.loads((OUT/"rows.json").read_text())
    manifest = json.loads((OUT/"manifest.json").read_text())
    for k, group in [("all", rows), ("first", [r for r in rows if r["seed"] == 0]),
                     ("unseen", [r for r in rows if r["id"] in manifest["unseen"]])]:
        if group:
            (OUT/f"{k}-exam.json").write_text(json.dumps(summarize(group)))
    rows = json.loads((OUT/"heights.json").read_text())
    result = {}
    for g, ctrl in [("fresh", "night/rows"), ("manual", "manual"), ("rotation", "rotation")]:
        table = {(r["id"], r["mode"]): r["rule"]
                 for r in json.loads(Path(f"outputs/{ctrl}.json").read_text())}
        data = [dict(id=r["id"], mode=r["mode"], seed=r["seed"], initial=r["base"],
                     adapted=r["safe"], rule=table[r["id"], r["mode"]])
                for r in rows if r["group"] == g]
        result[g] = summarize(data)
    (OUT/"heights-ci.json").write_text(json.dumps(result))


def choices():
    src = json.loads(Path("outputs/selection/series/selection.json").read_text())
    repairs = json.loads((OUT/"repairs.json").read_text())
    for mode in ("id", "code", "facts"):
        both = []
        for rev in (False, True):
            data = [r for r in src if r["mode"] == mode and r["reverse"] == rev]
            if [r["index"] for r in data] != list(range(len(repairs))):
                raise ValueError(mode)
            for r in data:
                row = repairs[r["index"]]
                r["ok"] = row["scores"].get(r["selected"], {}).get("ok", False)
            print(mode, rev, sum(r["ok"] for r in data), sum(r["position"] is None for r in data))
            both.append(data)
        print("same", sum(a["selected"] == b["selected"] and a["position"] is not None
                          for a, b in zip(*both, strict=True)),
              "both", sum(a["ok"] and b["ok"] for a, b in zip(*both, strict=True)))
    (OUT/"selection.json").write_text(json.dumps(src, ensure_ascii=False))


if __name__ == "__main__":
    intervals()
    choices()
