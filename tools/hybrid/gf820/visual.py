"""Check the contribution of every attachment separately at the gallery resolution."""

import json
from pathlib import Path

from tools.hybrid.gf816.experiment import write
from tools.hybrid.gf819.pixels import compare

ROOT = Path("outputs/gf820")


def count_changes(frame, diff=compare):
    seen = set()
    rows = []
    for row in frame["checks"]:
        image, job, opening = row["image"], row["job"], row["opening"]
        key = image, job, opening
        if key in seen:
            raise ValueError(f"Повтор проверки {key}")
        seen.add(key)
        pixels = diff(frame["images"][image], row["removed"])["pixels"]
        if not pixels:
            raise ValueError(f"Деталь не видна {key}")
        rows.append(dict(image=image, job=job, opening=opening, pixels=pixels))
    return rows


def main():
    images, cases, records = {}, [], []
    for number in range(1, 49):
        name = f"591-h{number:02d}"
        frame = json.loads((ROOT / "audit" / f"{name}.json").read_text())
        if frame["id"] != name or set(images).intersection(frame["images"]):
            raise ValueError(name)
        rows = count_changes(frame)
        images.update(frame["images"])
        cases.extend(frame["cases"])
        records.extend(rows)
    write(ROOT / "visibility.json", records)
    write(ROOT / "gallery.json", dict(images=images, cases=cases))
    print(len(images), len(cases), len(records), min(r["pixels"] for r in records))


if __name__ == "__main__":
    main()
