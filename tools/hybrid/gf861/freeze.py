"""Freeze houses before any engine evaluation. Never consult historic facades or labels."""

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy

from genfacade.schema import Plan, Sample
from tools.hybrid.fresh.arch37 import split
from tools.hybrid.fresh.pilot33 import families

ROOT = Path("outputs/gf861")
ARCHIVE = Path("/root/dev/gen-facade-30/tmp")


def keys(points):
    shell = Sample.model_construct(plan=Plan.model_construct(outline=points))
    return families.keys(shell)


def ring(points):
    return [(round(x * 1e6), round(y * 1e6)) for x, y in points]


class Index:
    def __init__(self):
        self.by_key = defaultdict(set)
        self.rings = defaultdict(list)
        self.sources = defaultdict(list)

    def add(self, points, source):
        for name, value in keys(points).items():
            self.by_key[name].add(value)
        self.rings[len(points)].append(split._normalize(ring(points)))
        self.sources[len(points)].append(source)

    def duplicate(self, points):
        current = keys(points)
        return any(current[k] in self.by_key[k] for k in ("plan", "shape"))

    def proximity(self, points):
        n = len(points)
        refs = numpy.asarray(self.rings[n])
        distance = numpy.full(len(refs), numpy.inf)
        for variant in split._orders(ring(points)):
            distance = numpy.minimum(distance, numpy.abs(refs - variant).max(axis=(1, 2)))
        best = int(distance.argmin())
        return {
            "coarse": keys(points)["coarse"] in self.by_key["coarse"],
            "distance": float(distance[best]),
            "nearest": self.sources[n][best],
            "near": bool(distance[best] <= split._NEAR + 1e-12),
        }


def history():
    samples = {
        "legacy": Path("/root/dev/gen-facade/data/samples/synthetic"),
        "pilot33": ARCHIVE / "gf33/site/synthetic",
        "first36": ARCHIVE / "gf36/verified/synthetic",
        "second36": ARCHIVE / "gf36/new/output/synthetic",
    }
    for source, folder in samples.items():
        for path in sorted(folder.glob("[!_]*.json")):
            yield source, path, json.loads(path.read_bytes())["plan"]["outline"]
    for path in sorted((ARCHIVE / "gf33/corpus/site").glob("houses/*/observed.json")):
        yield "gallery33", path, json.loads(path.read_bytes())["geometry"]["pts"]
    folders = {
        "371000": (ARCHIVE / "gf37/corrected/site", "houses/*/plan.json"),
        "391000": (ARCHIVE / "gf37/ready/site", "houses/*/plan.json"),
        "gf40": (Path("/root/dev/gf40/outputs"), "*/source/houses/*/plan.json"),
        "exam": (Path("/root/dev/gf-exam/outputs"), "**/source/houses/*/plan.json"),
        "research": (Path("outputs"), "**/source/houses/*/plan.json"),
    }
    for source, (folder, pattern) in folders.items():
        for path in sorted(folder.glob(pattern)):
            yield source, path, json.loads(path.read_bytes())["pts"]


def archive_index():
    index = Index()
    counts = Counter()
    sha = hashlib.sha256()
    for source, path, points in history():
        index.add(points, str(path))
        counts[source] += 1
        sha.update(json.dumps([str(path), points]).encode())
    expected = {
        "legacy": 9996,
        "pilot33": 1000,
        "gallery33": 240,
        "first36": 46,
        "second36": 47,
        "371000": 48,
        "391000": 48,
    }
    if not counts >= Counter(expected) or not counts["research"] or not counts["gf40"]:
        raise ValueError(f"Incomplete archive {counts}")
    return index, {"counts": counts, "sha256": sha.hexdigest()}


def historical_panels(index):
    files = (
        "gf91/train",
        "gf91/test",
        "gf91/confirm/outputs/gf91/test",
        "gf10/panel",
        "gf11/panel",
        "gf11/reserve",
    )
    checked = {}
    for stem in files:
        items = json.loads((Path("outputs") / f"{stem}.json").read_bytes())
        rows = items if isinstance(items, list) else sum(items.values(), [])
        for item in rows:
            points = json.loads((Path(item["dir"]) / "plan.json").read_bytes())["pts"]
            if not index.duplicate(points):
                index.add(points, item["dir"])
        checked[stem] = len(rows)
    return checked


def freeze(path, index):
    taken, rejected, rows, audit = Index(), [], {}, {}
    with path.open() as stream:
        header = json.loads(next(stream))
        for line in stream:
            h = json.loads(line)
            key = h["id"]
            if key in rows:
                continue
            if "reason" in h:
                rejected.append(h)
                continue
            points = h["plan"]["pts"]
            if index.duplicate(points) or taken.duplicate(points):
                rejected.append({"id": key, "seed": h["seed"], "reason": "plan/shape"})
                continue
            rows[key] = h
            audit[key] = {**keys(points), **index.proximity(points)}
            taken.add(points, key)
    if len(rows) != 24:
        raise ValueError(f"Too few plans {list(rows)}")
    return dict(header, houses=list(rows.values())), {"audit": audit, "rejected": rejected}


def save(path, doc):
    raw = json.dumps(doc, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
    if path.exists() and path.read_bytes() != raw:
        raise ValueError(f"Frozen file differs {path}")
    if not path.exists():
        path.write_bytes(raw)
    print(path, hashlib.sha256(raw).hexdigest())


if __name__ == "__main__":
    archive, manifest = archive_index()
    manifest["panels"] = historical_panels(archive)
    panel, details = freeze(ROOT / "proposals.jsonl", archive)
    print(manifest, len(details["rejected"]))
    save(ROOT / "panel.json", panel)
    save(ROOT / "contours.json", dict(manifest, **details))
