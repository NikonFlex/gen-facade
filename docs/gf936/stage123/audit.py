"""Сверка разметки DEV с повторной выгрузкой и источниками без чтения TEST."""

import csv
import hashlib
import json
import sys
from itertools import product
from pathlib import Path

import numpy as np
from PIL import Image

BASE = Path(__file__).resolve().parents[1]


def sides(plan):
    p = np.asarray(plan["outline"])
    lengths = np.linalg.norm(np.roll(p, 1, axis=0) - p, axis=1)
    return np.array([np.roll(a, k) for a in (lengths, lengths[::-1]) for k in range(len(p))])


def openings(record):
    values = {}
    for f in record["sheet"]["facades"]:
        for o in f["elements"]:
            if o["cls"] != "window":
                continue
            key = f["side"]["index"], o["id"]
            if key in values or (o["variant"] is not None and not o["variant"]["kind"]):
                raise ValueError(f"Недостоверное окно {key}")
            values[key] = o
    return values


def scope(y, h, eave):
    excess = y + h - eave
    if excess <= 1e-7:
        return "wall"
    if excess <= 0.01:
        return "boundary"
    return "upper" if y >= eave else "crossing"


def scan(r, root, folder):
    name = r["id"]
    if r["split"] not in {"train", "val"} or not name.startswith("st-"):
        raise ValueError("DEV only")
    data = json.loads((root / "samples/manual" / f"{name}.json").read_bytes())
    payload = (folder / f"{name}.json").read_bytes()
    copy = json.loads(payload)
    if hashlib.sha256(payload).hexdigest() != r["sha256"]:
        raise ValueError(name)
    if (
        any(d["id"] != name or d["split"] != r["split"] for d in (data, copy))
        or data["plan"] != copy["plan"]
    ):
        raise ValueError("plan or split mismatch")
    pics = {}
    paths = sorted((root / "stroim" / name[3:]).glob("facade*.jpg"))
    if [p.name for p in paths] != [f"facade{i}.jpg" for i in range(4)]:
        raise ValueError(f"Неполная серия {name}")
    for path in paths:
        with Image.open(path) as im:
            pixels = np.asarray(im.convert("L").resize((9, 8)))
            bits = pixels[:, 1:] > pixels[:, :-1]
            pics[hashlib.sha256(path.read_bytes()).hexdigest()] = int.from_bytes(
                np.packbits(bits).tobytes(), "big"
            )
    return data, copy, pics


def compare(a, b):
    x, y = a["sides"], b["sides"]
    err = round(float(np.min(np.max(abs(x - y[0]), axis=1))), 5) if x.shape == y.shape else None
    diff = min(
        ((u ^ v).bit_count() for u, v in product(a["pics"].values(), b["pics"].values())),
        default=None,
    )
    return err, diff, len(a["pics"].keys() & b["pics"].keys())


def inspect_windows(r, data, copy, ref):
    a, b = openings(data), openings(copy)
    for key in sorted(set(a) | set(b)):
        spec = (copy if key in b else data)["sheet"]["spec"]
        o = b[key] if key in b else a[key]
        delta = (
            max(abs(a[key][k] - b[key][k]) for k in ["x_m", "y_m", "w_m", "h_m"])
            if key in a and key in b
            else None
        )
        y, h = o["y_m"], o["h_m"]
        mark = scope(y, h, spec["eaves_m"])
        previous = ref[(r["id"], *key)] if key in b else "source_only"
        yield [
            r["id"],
            r["split"],
            *key,
            previous,
            mark,
            round(y + h - spec["eaves_m"], 5),
            round(delta, 5) if delta is not None else "export_only" if key in b else "source_only",
            o["variant"]["kind"] if o["variant"] is not None else "none",
        ]


def main(root, folder, out):
    ref = {
        (r["id"], int(r["side"]), r["element"]): r["scope"]
        for r in csv.DictReader(open(BASE / "windows.csv"))
    }
    cases = {"train": {}, "val": {}}
    with (out / "openings.csv").open("w") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(
            ["id", "split", "side", "item", "adapter", "physical", "excess_m", "delta_m", "variant"]
        )
        for r in csv.DictReader(open(BASE / "families.csv")):
            source, copy, pics = scan(r, root, folder)
            if r["excluded"]:
                continue
            cases[r["split"]][r["id"]] = dict(sides=sides(source["plan"]), pics=pics)
            writer.writerows(inspect_windows(r, source, copy, ref))
    with (out / "overlap.csv").open("w") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["train", "val", "length_linf_m", "min_dhash64", "equal_images"])
        for (x, a), (y, b) in product(cases["train"].items(), cases["val"].items()):
            writer.writerow([x, y, *compare(a, b)])


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
