"""Общий разбор OBJ и словарь меток компонентов BuildingNet."""

from enum import StrEnum
from pathlib import Path

import numpy


class Label(StrEnum):
    """Метки частей BuildingNet в порядке их номеров (`toplabels` в GNN/utils/IOU.py их репо)."""

    UNDETERMINED = "undetermined"
    WALL = "wall"
    WINDOW = "window"
    VEHICLE = "vehicle"
    ROOF = "roof"
    PLANT_TREE = "plant_tree"
    DOOR = "door"
    TOWER_STEEPLE = "tower_steeple"
    FURNITURE = "furniture"
    GROUND_GRASS = "ground_grass"
    BEAM_FRAME = "beam_frame"
    STAIRS = "stairs"
    COLUMN = "column"
    RAILING_BALUSTER = "railing_baluster"
    FLOOR = "floor"
    CHIMNEY = "chimney"
    CEILING = "ceiling"
    FENCE = "fence"
    POND_POOL = "pond_pool"
    CORRIDOR_PATH = "corridor_path"
    BALCONY_PATIO = "balcony_patio"
    GARAGE = "garage"
    DOME = "dome"
    ROAD = "road"
    ENTRANCE_GATE = "entrance_gate"
    PARAPET_MERLON = "parapet_merlon"
    BUTTRESS = "buttress"
    DORMER = "dormer"
    LANTERN_LAMP = "lantern_lamp"
    ARCH = "arch"
    AWNING = "awning"
    SHUTTERS = "shutters"


def parse(path: Path) -> tuple[numpy.ndarray, dict[str | None, numpy.ndarray]]:
    """Вершины OBJ и треугольники по объектам `o`: имя объекта → тройки номеров вершин (0-based).

    Грани до первого `o` — объект без имени: для BuildingNet таких нет, а голая 3D-модель
    (gf#393) бывает без групп. Многоугольная грань режется веером на треугольники.
    """
    points: list[list[float]] = []
    groups: dict[str | None, list[tuple[int, int, int]]] = {}
    current: str | None = None
    for line in path.read_text(errors="ignore").splitlines():
        head, _, rest = line.partition(" ")
        if head == "v":
            points.append([float(t) for t in rest.split()[:3]])
        elif head == "o":
            current = rest.strip()
        elif head == "f":
            ids = [int(t.split("/")[0]) - 1 for t in rest.split()]
            fan = [(ids[0], a, b) for a, b in zip(ids[1:], ids[2:], strict=False)]
            groups.setdefault(current, []).extend(fan)
    return (numpy.array(points),
            {name: numpy.array(tris) for name, tris in groups.items() if tris})
