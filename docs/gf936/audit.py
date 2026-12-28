"""Независимый пересчёт сводок DEV82 и проверка полноты выгрузки витрины."""

import csv
import hashlib
import json
import sys
from collections import Counter
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "gf934" / "results"
GROUPS = {"geometry", "consistency", "alignment", "harmony", "novelty"}


def read(root, name):
    with (root / name).open(encoding="utf-8") as file:
        return list(csv.DictReader(file))


def check_panel(root, original):
    source, report = (
        ("by-house.csv", "comparison.csv") if original else ("control-v2.csv", "summary-v2.csv")
    )
    refs = {r["id"]: int(r["windows"]) for r in read(root, "eave-audit.csv") if r["split"] == "val"}
    summary = read(root, report)
    expected = set(product(refs, ("934", "935", "936"), (r["arm"] for r in summary)))
    totals = {}
    for row in read(root, source):
        arm = row["arm"] if original else row["axes"] + "-" + row["method"]
        key = row["id"], row["seed"], arm
        if key not in expected:
            raise ValueError(f"{source} повтор или чужая запись {key}")
        expected.remove(key)
        p, t, h, issued = (int(row[k]) for k in ("predicted", "reference", "hits", "sheet"))
        if (
            t != refs[key[0]]
            or not 0 <= h <= min(p, t)
            or issued not in (0, 1)
            or (not issued and p)
        ):
            raise ValueError(f"Количество окон или статус {key}")
        counter = totals.setdefault(arm, Counter())
        counter.update(dict(hits=h, reference=t, predicted=p, issued=issued, runs=1))
    if expected:
        raise ValueError(f"{source} нет {len(expected)} результатов")
    for row in summary:
        c = totals[row["arm"]]
        f1 = 2 * c["hits"] / (c["predicted"] + c["reference"])
        if (
            abs(f1 - float(row["f1"])) > 0.000005
            or c["hits"] != int(row["hits"])
            or c["issued"] != int(row["sheets" if original else "returned"])
            or c["predicted"] != int(row["windows" if original else "n"])
        ):
            raise ValueError(f"{report} расходится {row['arm']}")
    return (
        len(refs),
        sum(c["runs"] for c in totals.values()),
        sum(c["issued"] for c in totals.values()),
    )


def gallery(path, meshes=None):
    seen = set()
    counts = Counter()
    for line in path.read_text().splitlines():
        row = json.loads(line)
        number = int(row["slot"])
        m = row["metrics"]
        if number in seen or set(m) != GROUPS or row["status"] != "completed":
            raise ValueError(f"Статус, повтор или неполные метрики {number}")
        if meshes:
            digest = hashlib.sha256((meshes / f"{number}.glb").read_bytes()).hexdigest()
            if digest != row["sha256"]:
                raise ValueError(f"Другая модель {number}")
        seen.add(number)
        counts["повтор seed"] += row["requested"] != row["seed"]
        counts["без нарушений"] += not m["geometry"]["rule_messages"]
        counts["фаза совпала"] += m["consistency"]["corner_phase_coherent"]
        counts.update(s.split(":")[0] for s in m["geometry"]["rule_messages"])
    if seen != set(range(1, 101)):
        raise ValueError(f"Неполная витрина, {len(seen)} домов")
    return dict(counts)


if __name__ == "__main__":
    for series in (True, False):
        print("DEV82, домов / запусков / листов", check_panel(ROOT, series))
    if len(sys.argv) > 1:
        print(gallery(*map(Path, sys.argv[1:])))
