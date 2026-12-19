"""Снимок эксперимента А для Lab. Читает только готовые отчёты, листы и запросы."""

import gzip
import json
import sqlite3
import sys
from pathlib import Path

import numpy

from genfacade.metrics import opening_matches
from genfacade.schema import ElementClass, FacadeSheet
from tools.final_eval import score

LAB = Path("data/metrics/frontier")
ROOFS = {"gable": "двускатная", "hip": "вальмовая", "flat": "плоская", "shed": "односкатная"}


def requests(root):
    prompts = {}
    for provider in ("codex", "gemini"):
        db = root / "journals" / provider / "calls.sqlite"
        with sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True) as conn:
            for key, prompt in conn.execute("SELECT id, prompt FROM calls WHERE id LIKE '%-r1'"):
                name = key.removeprefix(f"expa-{provider}-")
                if prompts.setdefault(name, prompt) != prompt:
                    raise ValueError(f"Разные запросы для {name}")
    return prompts


def describe(condition, grid):
    words = condition.split()
    floors = int(words[3])
    roof = ROOFS[words[6 + floors].removeprefix("roof:")]
    sides = [float(side.split()[0]) * grid for side in condition.split("<side>")[1:]]
    lengths = " · ".join(f"{size:g}" for size in sides)
    windows = condition.count("open:window")
    openings = f"Окон в плане — {windows}" if "mode:blind" not in words else "Окна скрыты"
    doors = condition.count("open:door") + condition.count("open:entrance")
    house = f"Коттедж, этажей — {floors}, крыша {roof}."
    return f"{house} Стены (м) — {lengths}. {openings}, дверей — {doors}."


def attach_house(row, mode, prompts, grid):
    prefix = f"{mode}-{row['id']}-p"
    row["parts"] = []
    for key in sorted(k for k in prompts if k.startswith(prefix)):
        condition = prompts[key].rsplit("Условие:\n", 1)[1].removesuffix("\nОтвет:")
        row["parts"].append({"key": key, "condition": condition, "text": describe(condition, grid)})
    if not row["parts"]:
        raise ValueError(prefix)


def pack(filename, data):
    raw = json.dumps(data, ensure_ascii=False).encode()
    (LAB / filename).write_bytes(gzip.compress(raw, mtime=0))


def windows(ref, sheet):
    counts = opening_matches.house_counts(ref, sheet)
    return counts[ElementClass.WINDOW][opening_matches.Threshold.LOOSE]


SCORED_STATUSES = {"PASS", "FAIL"}


def collect(root, mode, row, reference):
    ref = FacadeSheet.model_validate_json((reference / f"{row['id']}.json").read_bytes())
    for method, card in row["cards"].items():
        if card["status"] not in SCORED_STATUSES:
            continue
        path = root / "runs" / mode / method / f"{row['id']}.json"
        sheet = FacadeSheet.model_validate_json(path.read_bytes())
        card["windows"] = windows(ref, sheet)
        card["upper"] = windows(score.upper(ref), score.upper(sheet))


def compare(rows, method):
    gpt = "gpt-guard-retry"
    diff = []
    both = []
    for row in rows:
        cards = row["cards"]
        a, b = (cards[k]["status"] == "PASS" for k in (gpt, method))
        diff.append(a - b)
        if a and b:
            both.append(row)
    samples = numpy.random.default_rng(42).choice(diff, (30000, len(rows)))
    interval = numpy.percentile(samples.sum(axis=1), [2.5, 97.5]).tolist()
    return {"delta": sum(diff), "bounds": interval, "both": [r["id"] for r in both],
            "scores": {k: [f1(both, k, field) for field in ("windows", "upper")]
                       for k in (gpt, method)}}


def f1(rows, method, field):
    tp, fp, fn = numpy.sum([r["cards"][method][field] for r in rows], axis=0)
    return float(2 * tp / (2 * tp + fp + fn)) if tp else 0.0


def summarize(rows, method):
    cards = [r["cards"][method] for r in rows]
    valid = [c for c in cards if c["status"] in SCORED_STATUSES]
    return {"palette": sum("палитре" in (c["schema_err"] or "") for c in cards),
            "refused": sum(c["refused"] for c in cards),
            "zones_only": sum(c["hard_failed"] == ["zone_geometry"] for c in valid),
            "upper_hits": sum(c["upper"].tp for c in valid)}


def export(root, final):
    report = json.loads((root / "report.json").read_bytes())
    protocol = json.loads((root / "protocol.json").read_bytes())
    gallery = root / "gallery"
    rows = json.loads((gallery / "data.json").read_bytes())["modes"]
    prompts = requests(root)
    sheets = {}
    for mode, result in report["modes"].items():
        result["gallery"] = rows[mode]
        for row in rows[mode]:
            collect(root, mode, row, final / mode / "manual")
            attach_house(row, mode, prompts, protocol["grid_step_m"])
            for card in row["cards"].values():
                if path := card["svg"]:
                    sheets[path] = (gallery / path).read_text(encoding="utf-8")
        keys = ("gpt-guard-retry", "codex-feedback", "gemini-feedback")
        result["breakdown"] = {key: summarize(rows[mode], key) for key in keys}
        result["paired"] = {key: compare(rows[mode], key) for key in keys[1:]}
    report["protocol"] = protocol
    report["calls"] = {p: json.loads((root / f"calls-{p}-stats.json").read_bytes())[p]
                       for p in protocol["models"]}
    LAB.mkdir(parents=True, exist_ok=True)
    pack("frontier.bin", sheets)
    pack("requests.bin", prompts)
    (LAB / "frontier.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    export(Path(sys.argv[1]).resolve(), Path(sys.argv[2]))
