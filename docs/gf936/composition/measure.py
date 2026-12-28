"""Приёмка публичных планов и списков связей комнат, без привязки к именам проёмов."""

import csv
import json
import sys
from pathlib import Path


def center(o):
    return o["offset_m"] + o["width_m"] / 2


def level(o, wing):
    sill = o["sill_m"]
    eave = wing["eave_height_m"]
    full = wing["full_storeys"]
    attic = sill >= eave
    if attic and not wing["has_attic"]:
        raise ValueError(f"Мансарда не предусмотрена {o}")
    return min(full, 1 + int(sill / (eave / full))), attic


def links(c):
    rooms = c["graph"]["rooms"]
    ids = {r["room_id"] for r in rooms}
    if len(ids) != len(rooms):
        raise ValueError("Повтор комнаты")
    start = {r["room_id"] for r in rooms if r["role"] == "corridor" and r["storey_index"] == 1}
    connected = set(start)
    for _ in rooms:
        for a, b in c["graph"]["adjacencies"]:
            if a in connected or b in connected:
                connected.update([a, b])
    if len(start) != 1 or connected != ids:
        raise ValueError("Нет связи с коридором")
    walls = {w["wall_id"]: w for w in c["plan"]["walls"]}
    wings = {w["wing_id"]: w for w in c["plan"]["wings"]}
    owners = {}
    for r in rooms:
        for wid in r["wall_ids"]:
            wing = wings[walls[wid]["wing_id"]]
            if r["storey_index"] > wing["full_storeys"] or (
                r["in_attic"] and not wing["has_attic"]
            ):
                raise ValueError(f"Не существует этаж {r}")
            owners.setdefault((wid, r["storey_index"], r["in_attic"]), []).append(r)
    return walls, wings, owners


def offsets(o, c):
    below = [
        p
        for p in c["plan"]["openings"]
        if p["wall_id"] == o["wall_id"] and p["sill_m"] + p["height_m"] <= o["sill_m"]
    ]
    values = []
    for door in (False, True):
        distances = [
            abs(center(p) - center(o)) for p in below if (p["opening_id"] in c["doors"]) == door
        ]
        values.append(round(min(distances), 6) if distances else "")
    return values


def rows(k, c):
    walls, wings, owners = links(c)
    ops = c["plan"]["openings"]
    if not set(c["doors"]) <= {o["opening_id"] for o in ops}:
        raise ValueError("Неизвестный проём двери")
    for o in ops:
        wid = o["wall_id"]
        wall = walls[wid]
        wing = wings[wall["wing_id"]]
        storey, attic = level(o, wing)
        rooms = owners.get((wid, storey, attic), [])
        oid = o["opening_id"]
        role = c["doors"].get(oid, "window")
        yield [
            k,
            wid,
            oid,
            role,
            int(o["is_main_entrance"]),
            storey,
            int(attic),
            "|".join(sorted(r["room_id"] for r in rooms)),
            "|".join(sorted(r["role"] for r in rooms)),
            *offsets(o, c),
        ]


def main(source, destination):
    data = json.loads(source.read_text())
    indices = [*range(1, 101), 501, 502, 503]
    if set(data) != set(map(str, indices)):
        raise ValueError("Неполная витрина")
    with destination.open("w") as file:
        w = csv.writer(file, lineterminator="\n")
        w.writerow(
            [
                "slot",
                "wall",
                "opening",
                "role",
                "main",
                "storey",
                "attic",
                "room_ids",
                "room_roles",
                "window_m",
                "door_m",
            ]
        )
        for i in indices:
            w.writerows(rows(i, data[str(i)]))


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
