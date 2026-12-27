"""Разведочная проверка после пилота. Только копии старых заданий в памяти."""

import csv
import sys
from collections import defaultdict
from pathlib import Path

from archive import OUT, read, write_csv

import facadebench


def corrected(task, failures):
    if failures == "window_floor_coverage":
        # Верхний проём может относиться к жилой мансарде. Проверяем чувствительность
        # к снятию требования второго этажа. Геометрия листа не меняется.
        task["window_floors"] = [1]
    elif failures == "task_openings":
        mark = next(m for m in task["openings"] if m["type"] == "door" and m["width"] > 2.7)
        mark["type"] = "door_or_garage"
    else:
        raise ValueError(failures)
    return task


def replay(root):
    with (OUT / "audit.csv").open() as stream:
        for row in csv.DictReader(stream):
            if not row["failures"]:
                continue
            folder = root / row["mode"]
            name = row["id"] + ".json"
            task = read(folder / "task" / name)
            sheet = read(folder / "manual" / name)
            alternate = corrected(task, row["failures"])
            result = facadebench.evaluate(sheet, task=alternate, profile="0.2.1")
            yield dict(id=row["id"], mode=row["mode"], old=row["status"], new=result.status.value)


def signature(sheet):
    """Длины сторон с точностью 1 см, сдвиг начала и обратное направление допустимы."""
    lengths = [round(100 * f["side"]["length_m"]) for f in sheet["facades"]]
    return tuple(min(s[i:] + s[:i] for s in (lengths, lengths[::-1]) for i in range(len(s))))


def families(root):
    groups = defaultdict(list)
    manifest = read(Path("splits/manual_manifest.json"))["houses"]
    with (OUT / "audit.csv").open() as stream:
        archive = {row["id"] for row in csv.DictReader(stream)}
    if archive != {i for i, v in manifest.items() if v["split"] == "test"}:
        raise ValueError("Старый архив не совпал со списком проектов")
    for name, info in manifest.items():
        split = info["split"]
        if name in archive:
            sheet = read(root / "blind/manual" / f"{name}.json")
        else:
            body = read(OUT.parent / "dev82-replay/manual" / f"{name}.json")
            if body["split"] != split or split not in ("train", "val"):
                raise ValueError(name)
            sheet = body["sheet"]
        groups[signature(sheet)].append(f"{split}/{name}")
    return [dict(cm=str(k), members=" ".join(v)) for k, v in groups.items() if len(v) > 1]


if __name__ == "__main__":
    source = Path(sys.argv[1])
    write_csv("families.csv", families(source))
    write_csv("sensitivity.csv", list(replay(source)))
