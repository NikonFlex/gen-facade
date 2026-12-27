"""Повтор проверки 64 старых проектов. Сырые закрытые данные не нужны."""

import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

OUT = Path("outputs/gf934")
PANEL_HASH = "96cdebe9fd8ec69227211b0ad43b6c3406925b3889f46e5f5bb1cdeba7480e88"
METHODS = ("manual", "anchor", "gpt")


def read(path):
    return json.loads(path.read_bytes())


def panel(root):
    path = root / "panel24.json"
    if hashlib.sha256(path.read_bytes()).hexdigest() != PANEL_HASH:
        raise ValueError("Панель отличается от протокола")
    ids = [row["id"] for row in read(path) if row["mode"] == "blind" and row["challenger"] == "gpt"]
    if len(set(ids)) != 24 or len(ids) != 24:
        raise ValueError("Нужны 24 разных дома")
    return ids


def write_csv(name, rows):
    with (OUT / name).open("w") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def review(folder, name, frozen):
    import facadebench

    task = read(folder / "task" / f"{name}.json")
    sheet = read(folder / "manual" / f"{name}.json")
    report = facadebench.evaluate(sheet, task=task, profile="0.2.1")
    failures = [
        d.id
        for d in report.definitions
        if d.hard and report.checks[d.id].status is facadebench.Status.FAIL
    ]
    if report.status.value != frozen["status"] or sorted(failures) != sorted(frozen["fails"]):
        raise ValueError(f"Расхождение с архивом {folder.name} {name}")
    walls = sheet["facades"]
    windows = [e for w in walls for e in w["elements"] if e["cls"] == "window"]
    levels = sorted({e["floor"] for e in windows})
    lengths = [round(w["side"]["length_m"], 3) for w in walls]
    contour = [(a, w["side"]["orientation"]) for a, w in zip(lengths, walls, strict=True)]
    return dict(
        id=name,
        mode=folder.name,
        status=report.status.value,
        failures=" ".join(failures),
        issues=" / ".join(i.message for f in failures for i in report.checks[f].issues),
        required=task["window_floors"],
        present=levels,
        count=len(windows),
        outside_width=sum(not 0.6 <= e["w_m"] <= 1.8 for e in windows),
        short_storey=min(sheet["spec"]["floor_heights_m"]),
        longest=max(lengths),
        outline=hashlib.sha256(json.dumps(contour).encode()).hexdigest(),
    )


def performance(root, names, method):
    scores = read(root / "scores/blind" / f"{method}.json")
    rows = [scores[n] for n in names]
    tp, fp, fn = (sum(x) for x in zip(*(s["window"] for s in rows), strict=True))
    counts = Counter(s["status"] for s in rows)
    return dict(
        method=method,
        passed=counts["PASS"],
        failed=counts["FAIL"],
        refused=counts["REFUSED"],
        tp=tp,
        fp=fp,
        fn=fn,
        f1=2 * tp / (2 * tp + fp + fn),
    )


def main(root):
    ids = panel(root)
    rows = []
    for mode in ("blind", "with_openings"):
        frozen = read(root / "scores" / mode / "manual.json")
        if len(frozen) != 64 or set(ids) - frozen.keys():
            raise ValueError("Неполный архив")
        rows.extend(review(root / mode, name, row) for name, row in sorted(frozen.items()))
    write_csv("audit.csv", rows)
    write_csv("panel.csv", [performance(root, ids, method) for method in METHODS])


if __name__ == "__main__":
    main(Path(sys.argv[1]))
