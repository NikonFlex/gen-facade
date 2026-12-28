"""Проверка публичной выгрузки GLB и одинаковых PlanIR на витрине."""

import csv
import hashlib
import json
import re
import struct
import sys
from collections import Counter
from dataclasses import replace
from pathlib import Path


def generate(folder):
    from lume import pipeline
    from lume.cad.model import Lighting

    slots = pipeline.hundred_gallery_slots()
    base = slots[0]
    for i in range(1, 25):
        label = next(s.style_label for s in slots if s.style_profile_id == i)
        recipe = base.options.recipe.model_copy(update={"style_profile_id": i})
        slot = replace(
            base,
            style_profile_id=i,
            style_label=label,
            options=base.options.model_copy(update={"recipe": recipe}),
        )
        c = slot.solve()
        record = dict(
            details=c.solution.details.model_dump(mode="json"),
            plan=c.solution.plan.model_dump(mode="json"),
            spec=c.compiled.context.spec.model_dump(mode="json"),
            seed=c.rich.case.inputs.seed,
        )
        (folder / f"{i}.json").write_text(json.dumps(record))
        (folder / f"{i}.glb").write_bytes(c.mesh(Lighting.DAY))


def read(path):
    raw = path.read_bytes()
    size = struct.unpack_from("<I", raw, 12)[0]
    g = json.loads(raw[20 : 20 + size])
    geometry = []
    markers = Counter()
    for node in g["nodes"]:
        if node["extras"]["layer"] == "yard":
            continue
        for primitive in g["meshes"][node["mesh"]]["primitives"]:
            a = g["accessors"][primitive["attributes"]["POSITION"]]
            v = g["bufferViews"][a["bufferView"]]
            start = 28 + size + v.get("byteOffset", 0) + a.get("byteOffset", 0)
            geometry.append(hashlib.sha256(raw[start : start + 12 * a["count"]]).digest())
        match = re.fullmatch(r"decor:wall-\d+:(132|140|144|159):\d+", node["name"])
        if match:
            markers[match[1], node["extras"]["category"]] += 1
    return hashlib.sha256(b"".join(sorted(geometry))).hexdigest(), markers


def run(glbs, folder):
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(["series", "n", "catalog", "category", "count", "plan", "geometry"])
    for n in [*range(1, 101), 501, 502, 503]:
        geometry, markers = read(glbs / f"{n}-mesh.glb")
        for (item, category), count in sorted(markers.items()):
            out.writerow(["gallery", n, item, category, count, "", geometry])
        if not markers:
            out.writerow(["gallery", n, "", "", 0, "", geometry])
    walls = set()
    for i in range(1, 25):
        r = json.loads((folder / f"{i}.json").read_text())
        if r["details"]["style_profile_id"] != i or r["seed"] != 1:
            raise ValueError(i)
        walls.add(json.dumps(r["plan"]["walls"], sort_keys=True))
        geometry, _ = read(folder / f"{i}.glb")
        plan = hashlib.sha256(json.dumps(r["plan"], sort_keys=True).encode()).hexdigest()
        out.writerow(["control", i, "", "", "", plan, geometry])
    if len(walls) != 1:
        raise ValueError("Разные контуры")


if __name__ == "__main__":
    glbs, folder = map(Path, sys.argv[1:3])
    if "--generate" in sys.argv[3:]:
        folder.mkdir(parents=True, exist_ok=False)
        generate(folder)
    run(glbs, folder)
