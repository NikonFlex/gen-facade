"""Разделить выдачу листа, полное соблюдение правил и нарушения новых окон."""

import csv
import json
from collections import Counter
from pathlib import Path

OUT = Path("outputs/gf934")


def key(row):
    return int(row["seed"]), row.get("house", row.get("id")), row["axes"], row["method"]


def report(rows, diagnostics):
    issues = {}
    counts = Counter()
    seen = set()
    for entry in diagnostics:
        if key(entry) in issues:
            raise ValueError("Повтор нарушения")
        issues[key(entry)] = entry["messages"]
    for row in rows:
        k = key(row)
        if k in seen:
            raise ValueError(k)
        seen.add(k)
        errors = issues.pop(k, [])
        sheet = row["sheet"] == "1"
        if bool(errors) != (sheet and float(row["rules"]) < 1):
            raise ValueError(k)
        status = "missing" if not sheet else "clean"
        if errors:
            status = "input_only" if set(errors) == {"Угол: door"} else "violations"
        counts[row["axes"] + "-" + row["method"], status] += 1
        yield [*k, status, " | ".join(errors)]
    if issues or len(seen) != 225:
        raise ValueError("Неполная сверка")
    print(counts)


if __name__ == "__main__":
    logs = (OUT / f"v2-{s}/violations.jsonl" for s in range(934, 937))
    records = (json.loads(line) for path in logs for line in path.read_text().splitlines())
    with (OUT / "wall-control.csv").open() as source, (OUT / "quality.csv").open("w") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["seed", "id", "axes", "method", "status", "errors"])
        writer.writerows(report(csv.DictReader(source), records))
