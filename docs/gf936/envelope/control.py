"""Контроль чувствительности на №1. Измеряем копию выдачи с пропусками."""

import json
import sys
from pathlib import Path
from unittest.mock import patch

import screen
from coverage import inspect, meshes


def main(snapshot, folder):
    plan = json.loads(snapshot.read_text())["1"]["plan"]
    path = folder / "1-mesh.glb"
    original = list(meshes(path))

    def check(exclude):
        with patch.object(
            screen, "meshes", return_value=[p for p in original if p[1] not in exclude]
        ):
            rows = list(screen.measure(plan, path))
        return sum(row[1] for row in rows), sum(bool(row[-1]) for row in rows)

    normal = check(set())
    walls = check({"wall", "ground_storey", "upper_storey"})
    fills = check({"frame", "glass", "mullion", "door"})
    with patch(
        "coverage.meshes",
        return_value=[p for p in original if p[1] != "roof"]
        + [next(p for p in original if p[0] == p[1] == "roof")],
    ):
        lost = inspect(plan, path)[2]
    print(normal, walls, fills, lost)
    if normal != (0, 0) or walls[0] <= 10000 or not fills[1] or lost < 1:
        raise ValueError("Контроль пропустил дефект")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
