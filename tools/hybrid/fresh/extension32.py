"""gf#854 · Проверка сохранённых пятёрок на дополнительном проекте, без подбора."""

import argparse
import csv
import hashlib
import io
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path
from statistics import mean, median

DOCS = Path(__file__).resolve().parents[3] / "docs/hybrid/gf32"
STYLES = set(range(1, 25))
PROJECT = "osborne-extended-2021"


def verified(path, digest):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Другая редакция {path.name}")
    return data.decode("utf-8")


def registry():
    db = json.loads((DOCS / "extension.json").read_text())
    old = json.loads((DOCS / "results.json").read_text())
    families = {r["family"] for r in old["refs"].values()}
    if db["train"] is not False or db["scope"] != "technical_only":
        raise ValueError("Недопустимый режим реестра")
    for item in db["projects"].values():
        if item["train"] is not False or item["scope"] != db["scope"]:
            raise ValueError("Недопустимый режим проекта")
        if item["family"] in families:
            raise ValueError("Повторное семейство")
        families.add(item["family"])
        if item["stratum"] == "measured_historic":
            counts = item["windows"]
            if set(counts["ground"]) != set("NESW") or item["comparison"] != "counts_only":
                raise ValueError("Неполная опись исторического дома")
            if sum(sum(row.values()) for row in counts.values()) != item["count"]:
                raise ValueError("Разошлось число окон")
    return db


def check_sources(root, projects):
    paths = set()
    for line in (DOCS / "originals.sha256").read_text().splitlines():
        digest, name = line.split("  ")
        if name in paths or hashlib.sha256((root / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Повторный или изменённый источник {name}")
        paths.add(name)
    if Counter(Path(p).parent.name for p in paths) != {
        p["folder"]: p["files"] for p in projects.values()
    }:
        raise ValueError("Неполный комплект исходников")


def dimensions(row):
    flags = set(row["flags"].split("|"))
    if ("garage_datum" in flags) != (row["datum"] == "garage_slab"):
        raise ValueError("Проверьте отметку пола")
    values = []
    for field in ("width", "height", "sill"):
        inch, mm = row[field + "_in"], row[field + "_mm"]
        if field == "sill" and "sill_conflict" in flags:
            if mm or inch or len(set(row["other_sills_in"].split("|"))) < 2:
                raise ValueError("Конфликт подоконника скрыт")
            values.append(None)
        else:
            if not inch or not mm or Decimal(inch) * Decimal("25.4") != Decimal(mm):
                raise ValueError("Размеры не совпали")
            values.append(float(mm) / 1000)
    return values


def target(rows, *, strict, single=False):
    expected = dict(
        project=PROJECT,
        family="osborne-american-farmhouse",
        kind="window",
        train="false",
        scope="technical_only",
        count="1",
    )
    if len(rows) != 30 or {row["id"] for row in rows} != {f"AF{i:02}" for i in range(1, 31)}:
        raise ValueError("Нужны все марки по одному разу")
    if Counter(row["level"] for row in rows) != {"0": 19, "1": 11}:
        raise ValueError("Проверьте уровни")
    samples = []
    for row in rows:
        if not expected.items() <= row.items():
            raise ValueError("Источник или тип объекта")
        measures = dimensions(row)
        if strict and {"check_symbol", "garage_datum"}.intersection(row["flags"].split("|")):
            continue
        if single and row["area"] in {"glass_porch", "sink", "bay"}:
            continue
        samples.append(measures)
    columns = [[x for x in field if x is not None] for field in zip(*samples, strict=True)]
    return {"counts": list(map(len, columns)), "metres": list(map(median, columns))}


def selection(rows):
    groups = {name: {} for name in ("base", "kit", "skr", "lev2", "lev3")}
    expected = {
        (a, b, style, method)
        for a in ("kit", "skr", "lev2", "lev3")
        for b in ("kit", "skr")
        if a != b
        for style in STYLES
        for method in ("base", "variant")
    }
    for row in rows:
        anchor, old = row["direction"].split("-")
        if old not in ("kit", "skr"):
            continue
        style = int(row["style"])
        key = (anchor, old, style, row["method"])
        ids = tuple(map(int, row["attempts"].split()))
        if key not in expected or len(ids) != 5 or len(set(ids)) != 5 or int(row["missing"]) != 0:
            raise ValueError("Повтор или дефицит")
        expected.remove(key)
        group = groups["base" if row["method"] == "base" else anchor]
        if group.setdefault(style, ids) != ids:
            raise ValueError("Выбор зависит от прежней цели")
    if expected or any(set(g) != STYLES for g in groups.values()):
        raise ValueError("Неполный набор профилей")
    return groups


def profile(rows, ref):
    fields = list(zip(*rows, strict=True))
    errors = [mean(abs(x - y) for x in xs) for xs, y in zip(fields, ref, strict=True)]
    return dict(
        error=mean(errors),
        errors=errors,
        vertical=mean(errors[1:]),
        spread=mean(max(xs) - min(xs) for xs in fields),
    )


def counts(samples, baseline, field):
    changes = [r[field] - b[field] for r, b in zip(samples, baseline, strict=True)]
    return {
        "better": sum(x < -1e-9 for x in changes),
        "worse": sum(x > 1e-9 for x in changes),
        "ties": sum(abs(x) <= 1e-9 for x in changes),
    }


def summarize(samples, baseline):
    return {
        "profiles": len(samples),
        **counts(samples, baseline, "error"),
        "vertical_counts": counts(samples, baseline, "vertical"),
        "fields_m": [mean(s["errors"][i] for s in samples) for i in range(3)],
        **{field: mean(s[field] for s in samples) for field in ("error", "vertical", "spread")},
    }


def evaluate(groups, inventory, reference):
    results = {}
    for method, styles in groups.items():
        results[method] = [
            profile([inventory[style, i] for i in ids], reference["metres"])
            for style, ids in sorted(styles.items())
        ]
    return reference | {"methods": {k: summarize(v, results["base"]) for k, v in results.items()}}


def evaluate_frozen(db, inventory_path):
    card = db["projects"][PROJECT]
    source = verified(DOCS / card["window_table"], card["table_sha256"])
    windows = list(csv.DictReader(io.StringIO(source), delimiter="\t"))
    attempts = verified(DOCS / "attempts.csv", db["attempts_sha256"])
    groups = selection(csv.DictReader(io.StringIO(attempts)))
    houses = json.loads(verified(inventory_path, db["inventory_sha256"]))
    inventory = {(h["style"], h["id"]): h["values"] for h in houses if h["floors"] == 2}
    masks = {
        "main": target(windows, strict=True),
        "full": target(windows, strict=False),
        "single": target(windows, strict=True, single=True),
    }
    return {name: evaluate(groups, inventory, ref) for name, ref in masks.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("--sources", type=Path, required=True)
    args = parser.parse_args()
    db = registry()
    check_sources(args.sources, db["projects"])
    print(json.dumps(evaluate_frozen(db, args.inventory), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
