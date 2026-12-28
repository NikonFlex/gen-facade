"""Ограничение предложений для однообъёмного среза DEV82 до поиска."""

from math import hypot

from lume.contracts.detailing import CORNER_MARGIN_M
from lume.geometry.axes import _snap
from lume.geometry.lattice import LatticeOptions

# Высота полосы 11 из lume/compiler/ornament.py, _courses.
CORNICE = 0.12


def candidates(centers, length, wing, options):
    height, levels = wing
    grid = LatticeOptions()
    pitch = height / levels
    top_sill = _snap((levels - 1) * pitch + grid.sill_m)
    limit = height - CORNICE - top_sill
    sizes = tuple(size for size in options if size[1] <= limit + 1e-8)
    if not sizes or grid.head_m - grid.sill_m > limit + 1e-8:
        raise ValueError("Нет места под карнизом для резервного размера")
    margin = CORNER_MARGIN_M + max(grid.width_m, *(w for w, _ in sizes)) / 2
    return tuple(x for x in centers if min(x, length - x) >= margin), sizes


def adjust(plan, rows, options):
    (wing,) = plan.wings
    dims = wing.eave_height_m, wing.full_storeys
    lengths = {w.wall_id: hypot(w.end.x - w.start.x, w.end.y - w.start.y) for w in plan.walls}
    result = {}
    for key, centers in rows.items():
        result[key], sizes = candidates(centers, lengths[key[0]], dims, options)
    return result, sizes
