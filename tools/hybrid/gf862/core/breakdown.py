"""Descriptive cuts by morphology, from the frozen opening records."""

import json
from collections import defaultdict
from pathlib import Path

import numpy

ROOT = Path("outputs/gf862/grid")


def describe(items):
    openings = [o for h in items for o in h["openings"]]
    result = dict(
        houses=len(items),
        n=len(openings),
        empty=sum(not h["openings"] for h in items),
        lost=sum(h["losses"] for h in items),
        exceptions=sum(o["is_head_exception"] for o in openings),
    )
    for k, key in (("p", "max_err_m"), ("hard", "hard_max_err_m")):
        v = [o[key] for o in openings]
        for q in (50, 95, 100):
            result[k + str(q)] = float(numpy.percentile(v, q)) if v else None
    return result


def main():
    grouped = defaultdict(list)
    for h in json.loads((ROOT / "raw.json").read_text()):
        grouped[h["source"] + "/" + h["morphology"]].append(h)
    results = {name: describe(items) for name, items in sorted(grouped.items())}
    (ROOT / "breakdown.json").write_text(json.dumps(results, indent=2))
    table = [
        "# Ошибка восстановления по морфологии",
        "",
        "[Проверено по grid/raw.json] Ошибка проёма в миллиметрах, p50 / p95 / max. "
        "Пустые листы не дают измерений. Поправки считаются по модулю более 50 мм.",
        "",
        "| Источник и форма | Домов | Пусто | Проёмов | Гибкая | Жёсткая | Поправки | Потери |",
        "|---|---:|---:|---:|---|---|---:|---:|",
    ]
    for name, r in results.items():
        a, b = triplet(r, "p"), triplet(r, "hard")
        share = f"{r['exceptions'] / r['n']:.1%}" if r["n"] else "—"
        table.append(
            f"| {name} | {r['houses']} | {r['empty']} | {r['n']} | {a} | {b} | "
            f"{r['exceptions']} ({share}) | {r['lost']} |"
        )
    Path("docs/hybrid/gf862/morphology.md").write_text("\n".join(table) + "\n")


def triplet(r, k):
    return " / ".join(f"{r[k + q] * 1000:.1f}" for q in ("50", "95", "100")) if r["n"] else "—"


if __name__ == "__main__":
    main()
