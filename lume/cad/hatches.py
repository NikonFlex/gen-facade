"""Векторные швы в метрах. Одна сетка на всю стену, обрезка после раскладки."""

from functools import lru_cache
from math import floor

import shapely
from shapely import LineString, Point

from lume.cad.layers import Grid
from lume.contracts.enums import MaterialKind, TextureOrientation

STONE = (MaterialKind.NATURAL_STONE, MaterialKind.ARTIFICIAL_STONE)
SEAM = (MaterialKind.STANDING_SEAM, MaterialKind.METAL_PANEL)
TILE = (MaterialKind.SLATE, MaterialKind.CERAMIC_TILE)
BRICK = (MaterialKind.BRICK, MaterialKind.CLINKER_TILE)
PANEL = (MaterialKind.CONCRETE, MaterialKind.COMPOSITE_PANEL)
SMOOTH = (MaterialKind.PLASTER, MaterialKind.STUCCO, MaterialKind.LIME_WASH)


def ticks(lo, hi, pitch, phase):
    start = floor((lo - phase) / pitch)
    for i in range(start, floor((hi - phase) / pitch) + 1):
        yield i, phase + i * pitch


def joints(bounds, material, pitch, phase):
    left, bottom, right, top = bounds
    for i, z in ticks(bottom, top, pitch, 0):
        yield LineString([(left, z), (right, z)])
        width = pitch * (3 if material in BRICK else 1.5)
        offset = phase + (i % 2) * width / 2
        for j, x in ticks(left, right, width, offset):
            drift = 0.17 * pitch * ((i + j) % 3 - 1) if material in STONE else 0
            yield LineString([(x + drift, z), (x - drift, z + pitch)])
            if material in TILE:
                yield LineString([(x, z), (x + width / 2, z - 0.12 * pitch), (x + width, z)])


def courses(bounds, m, grid):
    p, direction, phase = max(grid[0], 0.2), grid[1], grid[2]
    grid = (p, direction, phase)
    x, y, u, v = bounds
    if m in (*STONE, *TILE, *BRICK):
        yield from joints(bounds, m, p, phase)
    elif m is MaterialKind.GLASS:
        yield LineString([(x, y), (u, v)])
    elif m not in SMOOTH:
        yield from boards(bounds, m, grid)


def boards(bounds, m, grid):
    x, y, u, v = bounds
    p, direction, phase = grid
    vertical = m in SEAM or direction is TextureOrientation.VERTICAL
    if vertical or m in PANEL or direction is TextureOrientation.GRID:
        for _, s in ticks(x, u, p, phase):
            yield LineString([(s, y), (s, v)])
            if m in SEAM:
                yield LineString([(s + 0.025, y), (s + 0.025, v)])
    if not vertical or m in PANEL or m is MaterialKind.LOG:
        for _, z in ticks(y, v, p, phase):
            yield LineString([(x, z), (u, z)])
            if m is MaterialKind.LOG:
                yield Point(x + p / 2, z + p / 2).buffer(p * 0.44).exterior
                yield Point(u - p / 2, z + p / 2).buffer(p * 0.44).exterior


@lru_cache(maxsize=2048)
def lines(shape, material, grid: Grid):
    strokes = list(courses(shape.bounds, material, grid))
    parts = shapely.get_parts(shapely.intersection(strokes, shape)) if strokes else ()
    return tuple(s for s in parts if isinstance(s, LineString) and s.length > 1e-7)
