"""Агрегаты по пяти синтетическим сериям gf#859. Читает исходники и печатает JSON."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from genfacade.config import Contours, Synthetic
from genfacade.datasets.synthetic import contour
from genfacade.schema import ContourKind, Plan, Sample, Source, Split
from tools import corpus_audit
from tools.hybrid.fresh.pilot33 import families

_KEYS = ("oriented", "plan", "shape", "coarse")
_PUBLISHED = {
    "pilot33": ("gf33/site", 1000),
    "gallery33": ("gf33/corpus/site", 240),
    "first36": ("gf36/verified", 46),
    "second36": ("gf36/new/output", 47),
}


def geometry(points: list) -> dict:
    """Для сравнения студии и Sample нужен только наружный контур."""
    plan = Plan.model_construct(outline=points)
    shell = Sample.model_construct(plan=plan)
    diagonal = any(
        x != points[i - 1][0] and y != points[i - 1][1] for i, (x, y) in enumerate(points)
    )
    axes = zip(*points, strict=True)
    return dict(
        families.keys(shell),
        oriented=corpus_audit._outline_signature(plan),
        size=tuple(round(max(v) - min(v), 6) for v in axes),
        form="diagonal" if diagonal else families.form(shell),
    )


def measure_sample(data: dict) -> dict:
    if Source(data["source"]) is not Source.SYNTHETIC:
        raise ValueError("Разрешён только synthetic")
    spec = data["sheet"]["spec"]
    return dict(
        geometry(data["plan"]["outline"]),
        split=Split(data["split"]),
        floors=spec["floors"],
        roof=spec["roof"]["kind"],
        texts=len(data["texts"]),
    )


def _overlap(rows: list[dict], key: str) -> dict:
    groups = Counter(r[key] for r in rows)
    train = {r[key] for r in rows if r["split"] is Split.TRAIN}
    val = [r[key] for r in rows if r["split"] is Split.VAL]
    return {
        "distinct": len(groups),
        "largest": max(groups.values()),
        "shared": len(train.intersection(val)) if val else None,
        "val_seen": sum(v in train for v in val) if val else None,
    }


def summarize(rows: list[dict]) -> dict:
    sizes = Counter(r["size"] for r in rows)
    squares = Counter(
        r["split"] or "gallery"
        for r in rows
        if r["form"] is families.Form.RECTANGLE and r["size"][0] == r["size"][1]
    )
    with_text = sum(bool(r["texts"]) for r in rows) if rows[0]["texts"] is not None else None
    return {
        "n": len(rows),
        "split": Counter(r["split"] for r in rows if r["split"]),
        "with_text": with_text,
        "forms": Counter(r["form"] for r in rows),
        "kinds": Counter(r["kind"] for r in rows),
        "floors": Counter(r["floors"] for r in rows),
        "roofs": Counter(r["roof"] for r in rows),
        "dimensions": len(sizes),
        "max_at_size": max(sizes.values()),
        "squares": squares,
        "axes_m": [
            {"min": min(v), "max": max(v), "distinct": len(set(v))}
            for v in zip(*sizes, strict=True)
        ],
        "keys": {key: _overlap(rows, key) for key in _KEYS},
    }


def _legacy(data: dict, rules: Synthetic) -> dict:
    row = measure_sample(data)
    kind = contour.pick(int(data["id"].removeprefix("rect-")), rules)
    projection = {ContourKind.T, ContourKind.ANNEX, ContourKind.BAY}
    if row["form"] != (families.Form.PROJECTION if kind in projection else kind):
        raise ValueError("Форма не совпадает с выбором по зерну")
    return dict(row, kind=kind)


def _gallery(data: dict) -> dict:
    house = data["geometry"]
    cfg = house["c"]
    return dict(
        geometry(house["pts"]),
        split=None,
        texts=None,
        kind=cfg["plan"],
        floors=cfg["floors"],
        roof=cfg["roof"],
    )


def _reader(folder: Path, series: str, read):
    if series == "legacy":
        build = read(folder / "_build.json")
        raw = build["config"]["synthetic"]["contours"]
        rules = Synthetic.model_construct(contours=Contours.model_validate(raw))
        return lambda data: _legacy(data, rules)
    if series == "gallery33":
        return _gallery
    if series == "pilot33":
        kinds = {r["id"]: r["kind"] for r in read(folder / "rows.json")}
    else:
        kinds = {r["id"]: r["outline"] for r in read(folder / "projects.json")}
    return lambda data: dict(measure_sample(data), kind=kinds[data["id"]])


def audit(folder: Path, series: str, expected: int) -> dict:
    digest = hashlib.sha256()

    def read(path: Path):
        raw = path.read_bytes()
        digest.update(hashlib.sha256(raw).digest())
        return json.loads(raw)

    measure = _reader(folder, series, read)
    if series == "gallery33":
        files = folder.glob("houses/*/observed.json")
    else:
        source = folder if series == "legacy" else folder / "synthetic"
        files = (p for p in source.glob("*.json") if not p.name.startswith("_"))
    rows = [measure(read(p)) for p in sorted(files)]
    if len(rows) != expected:
        raise ValueError(f"{series} содержит {len(rows)} записей при ожидаемых {expected}")
    return dict(summarize(rows), sha256=digest.hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("legacy", type=Path)
    parser.add_argument("--root", type=Path, default=Path("tmp"))
    args = parser.parse_args()
    report = {"legacy": audit(args.legacy, "legacy", 9996)}
    for series, (path, count) in _PUBLISHED.items():
        report[series] = audit(args.root / path, series, count)
    print(json.dumps(report, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
