"""Дополнительная проверка с неизменной val и удалением близких обучающих планов."""

import json
from pathlib import Path
from sys import argv

from genfacade.datasets import store
from genfacade.schema import Source, Split
from tools.hybrid.fresh.corpus33 import release
from tools.hybrid.fresh.corpus36 import build
from tools.hybrid.fresh.pilot33.generate import dumps

from . import split


def exclude(rows, points, threshold):
    validation = [points[r["id"]] for r in rows if r["split"] == Split.VAL]
    return sorted(
        r["id"]
        for r in rows
        if r["split"] == Split.TRAIN
        and any(
            (d := split._distance(points[r["id"]], val)) is not None and d <= threshold + 1e-12
            for val in validation
        )
    )


def records(site, rows):
    expected = {r["id"]: r["split"] for r in rows}
    results, points = {}, {}
    for part in split.PARTS:
        for line in (site / "step1" / f"{part}.jsonl").read_text().splitlines():
            record = json.loads(line)
            key = record["id"]
            if key in results or expected.get(key) != part:
                raise ValueError(f"{key} · часть или повтор шага 1")
            sample = store.read(site, Source.SYNTHETIC, key)
            if sample.plan is None or sample.split != part or sample.id != key:
                raise ValueError(f"{key} · расхождение с планом")
            points[key] = [(round(x * 1e6), round(y * 1e6)) for x, y in sample.plan.outline]
            results[key] = sample, record
    if results.keys() != expected.keys():
        raise ValueError("Неполный набор")
    return results, points


def prepare(site, dest):
    rows = release.read(site / "projects.json")
    for row in rows:
        row["split"] = Split(row["split"])
    split.verify(rows)
    results, points = records(site, rows)
    limits = (0.025, split._NEAR, 0.075)
    sensitivity = {str(t): exclude(rows, points, t) for t in limits}
    removed = set(sensitivity[str(split._NEAR)])
    kept = [r for r in rows if r["id"] not in removed]
    stats = {"excluded": sensitivity, "threshold": split._NEAR, "families": split.verify(kept)}
    dest.mkdir()
    stats.update(build.write(dest, kept, results))
    stats["inputs"] = split.audit(dest, kept, build.settings())
    if stats["inputs"]["outline"]["near"] or stats["inputs"]["outline"]["unmatched"]:
        raise ValueError("Сохранилась близкая пара или потерян тип контура")
    if (dest / "step1/val.jsonl").read_bytes() != (site / "step1/val.jsonl").read_bytes():
        raise ValueError("Изменена проверочная часть")
    for row in kept:
        path = Path(Source.SYNTHETIC) / f"{row['id']}.json"
        if (site / path).read_bytes() != (dest / path).read_bytes():
            raise ValueError(f"{path} · изменён Sample")
    (dest / "report.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n")
    (dest / "ids.json").write_text(dumps({r["id"]: r["split"] for r in kept}))
    return stats


if __name__ == "__main__":
    root = Path(argv[2])
    report = prepare(Path(argv[1]), root)
    archive = root / "strict.zip"
    release.pack(root, [p for p in root.rglob("*") if p.is_file()], archive)
    release.verify(archive)
    print(report["step1"], report["step4"], report["excluded"])
