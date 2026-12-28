"""Явные номера декора и категории выходного GLB. Без оценки стиля по цвету."""

import csv
import json
import struct
import sys
from collections import Counter
from pathlib import Path


def summarize(path):
    data = path.read_bytes()
    size = struct.unpack_from("<I", data, 12)[0]
    nodes = json.loads(data[20 : 20 + size])["nodes"]
    result = Counter()
    for node in nodes:
        fields = node["name"].split(":")
        layer = node["extras"]["layer"]
        role = node["extras"]["category"]
        if len(fields) == 4 and fields[0] == "decor":
            result[int(fields[2]), layer, role] += 1
        if layer == "yard" and role == "apron":
            result[0, layer, role] += 1
    return result


if __name__ == "__main__":
    labels = {
        int(r["item"]): r["label"]
        for r in csv.DictReader(
            open(Path(__file__).resolve().parents[2] / "research/styles-24x183.tsv"), delimiter="\t"
        )
    }
    labels[0] = "Участок без номера декора"
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(["series", "id", "name", "layer", "category", "nodes", "houses"])
    for folder in map(Path, sys.argv[1:]):
        all_nodes = Counter()
        cases = Counter()
        for k in [*range(1, 101), 501, 502, 503]:
            observed = summarize(folder / f"{k}-mesh.glb")
            all_nodes.update(observed)
            cases.update(observed.keys())
        for key, n in sorted(all_nodes.items()):
            item, layer, role = key
            out.writerow([folder.name, item, labels[item], layer, role, n, cases[key]])
