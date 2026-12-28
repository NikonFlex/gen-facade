"""Аудит происхождения DEV. Ключ контура инвариантен к началу обхода, повороту и отражению."""

import csv
import json
import sys
from collections import defaultdict
from hashlib import sha256
from pathlib import Path


def shape(sides):
    # Как в gf934/sensitivity.py. Разные углы при тех же длинах объединяются.
    lengths = [round(100 * side["length_m"]) for side in sides]
    ring = min(
        order[i:] + order[:i] for order in (lengths, lengths[::-1]) for i in range(len(order))
    )
    return sha256(str(ring).encode()).hexdigest()[:16]


def reason(row):
    if row["clean"] != "1":
        return "unclean"
    if row["id"] in {"st-24648", "st-51609"}:
        return "shared-val-outline"
    if row["id"] in {"st-48320", "st-53372"}:
        return "entrance-height"
    return ""


def audit(rows):
    groups = defaultdict(set)
    for row in rows:
        key, split = row["id"], row["split"]
        raw = Path(f"outputs/dev82-replay/manual/{key}.json").read_bytes()
        record = json.loads(raw)
        if split not in {"train", "val"} or (record["id"], record["split"]) != (key, split):
            raise ValueError(key)
        outline = shape(record["plan"]["sides"])
        if not reason(row):
            groups[outline].add(split)
        yield [key, split, record["source"], outline, reason(row), sha256(raw).hexdigest()]
    if any(len(splits) > 1 for splits in groups.values()):
        raise ValueError("Общий контур TRAIN и VAL")


if __name__ == "__main__":
    with Path("docs/data/dev82-v2.csv").open() as stream:
        writer = csv.writer(sys.stdout, lineterminator="\n")
        writer.writerow(["id", "split", "source", "outline", "excluded", "sha256"])
        writer.writerows(audit(csv.DictReader(stream)))
