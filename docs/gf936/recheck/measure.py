"""Дневная сотня. Измерения на опубликованном плане, ведомости и цветах GLB."""

import csv
import json
import math
import struct
import sys
from collections import Counter
from pathlib import Path


def center(opening):
    return opening["offset_m"] + opening["width_m"] / 2


def mirrored(windows, span, tolerance):
    def pair(a, b):
        return abs(center(a) + center(b) - span) <= tolerance + 1e-8 and all(
            abs(a[key] - b[key]) < 0.001 for key in ("sill_m", "height_m", "width_m")
        )

    return sum(any(pair(a, b) for b in windows) for a in windows)


def street(plan, details):
    (entry,) = [o for o in plan["openings"] if o["is_main_entrance"]]
    (wall,) = [w for w in plan["walls"] if w["wall_id"] == entry["wall_id"]]
    span = math.dist(*(tuple(wall[end][k] for k in ("x", "y")) for end in ("start", "end")))
    side = [o for o in plan["openings"] if o["wall_id"] == wall["wall_id"]]
    doors = {o["opening_id"] for o in details["opening_details"] if o["is_door"]}
    windows = [o for o in side if o["opening_id"] not in doors]
    lower = [o for o in side if o["sill_m"] < 3]
    bottom = [o for o in windows if o["sill_m"] < 3]
    top = [o for o in windows if o["sill_m"] >= 3]
    return {
        "entry_error_m": round(abs(center(entry) - span / 2), 4),
        "lower": len(bottom),
        "lower10": mirrored(bottom, span, 0.1),
        "lower40": mirrored(bottom, span, 0.4),
        "upper": len(top),
        "upper10": mirrored(top, span, 0.1),
        "upper40": mirrored(top, span, 0.4),
        "vertical": sum(any(abs(center(a) - center(b)) <= 0.001 for b in lower) for a in top),
        "above_window": sum(any(abs(center(a) - center(b)) <= 0.001 for b in bottom) for a in top),
    }


def finishes(details):
    zones = {(x["wall_id"], x["role"]): x for x in details["finish_zones"]}
    matches = Counter()
    for (wall, role), zone in zones.items():
        if role == "gable_field":
            adjacent = zones.get((wall, "upper_storey")) or zones[wall, "ground_storey"]
            if zone["color"] == adjacent["color"] and zone["material"] == adjacent["material"]:
                matches["continuous"] += 1
            matches["same" if zone["color"] == adjacent["color"] else "contrast"] += 1
    shapes = Counter(x["shape"] for x in details["opening_details"] if not x["is_door"])
    elements = {x["catalog_item_id"] for x in details["decor_placements"]}
    return {
        "continuous": matches["continuous"],
        "same": matches["same"],
        "contrast": matches["contrast"],
        "slope": sum(bool(o.get("head_profile_m")) for o in details["opening_details"]),
        "ridge": sum(len(o.get("head_profile_m") or []) == 3 for o in details["opening_details"]),
        "trapezoid": shapes["trapezoid"],
        "triangle": shapes["triangular"],
        "mixed": int(len(set(shapes) - {"rectangular", "french"}) > 1),
        "address": int(71 in elements),
        "mail": int(72 in elements),
        "bell": int(73 in elements),
        "sconce": int(133 in elements),
    }


def verify_equipment(names, details, number, path):
    ends = {71: "digits", 72: "slot", 73: "bell", 133: "hood"}
    for item in details["decor_placements"]:
        code = item["catalog_item_id"]
        if code not in ends:
            continue
        if code == 71 and item["house_number"] != number:
            raise ValueError(f"{path}: номер на табличке")
        if f"decor:{item['decor_id']}:{ends[code]}" not in names:
            raise ValueError(f"{path}: нет геометрии {code}")


def inspect_mesh(path, details, number):
    data = path.read_bytes()
    size = struct.unpack_from("<I", data, 12)[0]
    scene = json.loads(data[20 : 20 + size])
    names = {node["name"] for node in scene["nodes"] if "mesh" in node}
    verify_equipment(names, details, number, path)
    colors = set()
    system = set()
    yard = set()
    for node in scene["nodes"]:
        if "mesh" not in node:
            continue
        meta = node["extras"]
        if meta["layer"] == "yard":
            yard.add(meta["category"])
        if meta["category"] in {"drain", "clamp", "gutter", "funnel"}:
            primitive = scene["meshes"][node["mesh"]]["primitives"][0]
            attr = scene["accessors"][primitive["attributes"]["COLOR_0"]]
            view = scene["bufferViews"][attr["bufferView"]]
            if attr["componentType"] != 5121:
                raise ValueError("Ожидался цвет в байтах")
            start = 28 + size + view.get("byteOffset", 0) + attr.get("byteOffset", 0)
            rgb = data[start : start + 3].hex()
            system.add(rgb)
            if meta["category"] == "drain":
                colors.add(rgb)
    return {
        "planters": sum(
            name.endswith(":pot") and name.startswith("yard:planter:") for name in names
        ),
        "system_colors": len(system),
        "pipes": "|".join(sorted(colors)),
        "ramp": int("garage_ramp" in yard),
        "gate": int("gate" in yard),
        "pad": int("parking_pad" in yard),
    }


def measure(folder, meshes):
    for n in range(1, 101):
        doc = json.loads((folder / f"{n}.json").read_text())
        yield {
            "slot": n,
            "style": doc["style"],
            **street(doc["plan"], doc["details"]),
            **finishes(doc["details"]),
            **inspect_mesh(meshes / f"{n}-mesh.glb", doc["details"], n),
        }


if __name__ == "__main__":
    rows = list(measure(Path(sys.argv[1]), Path(sys.argv[2])))
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
