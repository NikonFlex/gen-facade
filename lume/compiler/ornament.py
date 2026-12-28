"""Полосы, угловые детали и заполнение глухих ячеек."""

from itertools import pairwise
from math import ceil

import shapely

from lume.compiler.joinery import SHUTTERS
from lume.compiler.layout import opening_box, polygon_points
from lume.contracts import DecorElementKind, DecorPlacement, MaterialKind, PedimentKind, ShutterKind

_PROJECTION_M = {54: 0.25, 71: 0.031, 72: 0.125, 73: 0.043, 133: 0.205}

_KIND_IDS = {
    DecorElementKind.QUOIN_RUST: 8,
    DecorElementKind.CORNER_BOARD: 9,
    DecorElementKind.BELT_COURSE: 10,
    DecorElementKind.EAVE_CORNICE: 11,
    DecorElementKind.PILASTER: 5,
    DecorElementKind.FRIEZE_PANEL: 20,
    DecorElementKind.CORBEL_BRACKET: 16,
    DecorElementKind.FLOWER_BOX: 54,
    DecorElementKind.GABLE_BARGEBOARD: 112,
    DecorElementKind.TIMBER_BEAM_V: 1,
    DecorElementKind.TIMBER_BEAM_H: 2,
    DecorElementKind.TIMBER_BRACE: 3,
}


def prepare(w):
    for kind in w.rule.decor_kinds:
        w.structural(_KIND_IDS[kind])
    if w.rule.profile_id in (8, 9, 10):
        w.structural(54)
        w.structural(20)
    if w.rule.profile_id in (11, 23):
        w.structural(5)
    if w.rule.shutter_kind is not ShutterKind.NONE:
        w.structural(next(n for n, v in SHUTTERS.items() if v is w.rule.shutter_kind))
    if w.rule.pediment_kind is not PedimentKind.NONE:
        numbers = {
            PedimentKind.TRIANGULAR: 39,
            PedimentKind.SEGMENTAL_ARCH: 40,
            PedimentKind.STRAIGHT_HOOD: 41,
            PedimentKind.KEYSTONE_LINTEL: 41,
        }
        w.structural(numbers[w.rule.pediment_kind])


def place(w, n, kind, poly):
    if (
        n not in w.ids
        or poly.area < 0.0001
        or poly.bounds[0] < -1e-9
        or poly.bounds[2] > w.width + 1e-9
        or w.occupied.intersection(poly).area > 1e-10
    ):
        return False
    material = w.rule.palette.secondary_material
    if n in (1, 2, 3, 4, 9, 20, 112):
        material = MaterialKind.TIMBER_CLADDING
    if kind in (
        DecorElementKind.LIGHT_FIXTURE,
        DecorElementKind.EQUIPMENT,
        DecorElementKind.ROOF_WINDOW,
    ):
        material = MaterialKind.METAL_PANEL
    if n == 8:
        material = MaterialKind.NATURAL_STONE
    w.decor.append(
        DecorPlacement(
            decor_id=f"{w.id}:{n}:{len(w.decor)}",
            catalog_item_id=n,
            wall_id=w.id,
            kind=kind,
            polygon_m=polygon_points(poly),
            house_number=w.recipe.options.house_number if n == 71 else None,
            projection_m=_PROJECTION_M[n] if n in _PROJECTION_M else 0.08,
            material=material,
            color=w.rule.trim_color,
            style_evidence=w.ids[n],
        )
    )
    w.recipe.used.add(n)
    w.occupied = w.occupied.union(poly)
    return True


def _strip(w, n, kind, poly):
    if n in w.ids:
        for piece in shapely.get_parts(poly.difference(w.occupied)):
            if isinstance(piece, shapely.Polygon) and not piece.interiors:
                place(w, n, kind, piece)


def _courses(w):
    for n, z, kind in (
        (11, w.height, DecorElementKind.EAVE_CORNICE),
        (20, w.height - 0.14, DecorElementKind.FRIEZE_PANEL),
        (12, 0, DecorElementKind.BELT_COURSE),
    ):
        _strip(w, n, kind, shapely.box(0, z - 0.12, w.width, z))
    if w.wing.full_storeys == 2:
        _strip(
            w, 10, DecorElementKind.BELT_COURSE, shapely.box(0, w.pitch - 0.12, w.width, w.pitch)
        )
    for j in range(ceil(w.width)):
        x = j + 0.45
        place(
            w,
            16,
            DecorElementKind.CORBEL_BRACKET,
            shapely.box(x, w.height - 0.5, x + 0.12, w.height - 0.27),
        )


def _corners(w, blocked):
    for end, sign, node in ((0, 1, w.axis.wall.start), (w.width, -1, w.axis.wall.end)):
        if node in blocked:
            continue
        if 8 in w.ids:
            _stones(w, end, sign)
        else:
            board = shapely.box(end, 0, end + sign * 0.14, w.height)
            _strip(w, 9, DecorElementKind.CORNER_BOARD, board)
        pier = shapely.box(end + sign * 0.4, 0, end + sign * 0.58, w.height)
        _strip(w, 5, DecorElementKind.PILASTER, pier)


def _stones(w, end, sign):
    count = ceil(w.height / 0.3)
    for i in range(count):
        reach = 0.36 if i % 2 == 0 else 0.24
        stone = shapely.box(
            end, i * w.height / count, end + sign * reach, (i + 1) * w.height / count - 0.012
        )
        _strip(w, 8, DecorElementKind.QUOIN_RUST, stone)


def blocked_corners(walls):
    blocked = set()
    for w in walls:
        for end, node in ((0, w.axis.wall.start), (w.width, w.axis.wall.end)):
            if w.holes.distance(shapely.LineString([(end, 0), (end, w.height)])) < 0.4:
                blocked.add(node)
    return blocked


def _beam(a, b):
    return shapely.LineString([a, b]).buffer(0.047, cap_style="flat")


def _brace(w, cell, index):
    x, y, r, t = cell.bounds
    if min(r - x, t - y) < 0.36 or cell.intersection(w.occupied).area > 1e-9:
        return
    rising = _beam((x, y), (r, t)).intersection(cell)
    falling = _beam((x, t), (r, y)).intersection(cell)
    cross = 4 in w.ids and (index % 2 == 0 or 3 not in w.ids)
    n = 4 if cross else 3
    shape = rising.union(falling) if cross else falling if index % 2 else rising
    _strip(w, n, DecorElementKind.TIMBER_BRACE, shape)


def _timber(w):
    if not w.ids.keys() & {1, 2, 3, 4}:
        return
    face = w.body.union(w.gable)
    top = face.bounds[3]
    bays = ceil(w.width / 1.5)
    axes = [j * w.width / bays for j in range(bays + 1)]
    levels = sorted({0, w.pitch, w.height, (w.height + top) / 2, top})
    if w.gable.area:
        axes = sorted(set(axes + [w.width / 2]))
    for x in axes:
        post = face.intersection(shapely.box(x - 0.06, 0, x + 0.06, top))
        _strip(w, 1, DecorElementKind.TIMBER_BEAM_V, post)
    for z in levels:
        rail = face.intersection(shapely.box(0, z - 0.06, w.width, z + 0.06))
        _strip(w, 2, DecorElementKind.TIMBER_BEAM_H, rail)
    _cells(w, face, axes, levels)


def _cells(w, face, axes, levels):
    for j, (a, b) in enumerate(pairwise(axes)):
        for y, t in pairwise(levels):
            cell = shapely.box(a + 0.06, y + 0.06, b - 0.06, t - 0.06)
            clipped = cell.intersection(face)
            if clipped.area > 0.15:
                _brace(w, clipped, j)


def _gable_boards(w):
    if w.gable.area:
        for a, b in pairwise(w.gable.exterior.coords):
            if a[1] != b[1]:
                board = _beam(a, b).intersection(w.gable)
                _strip(w, 112, DecorElementKind.GABLE_BARGEBOARD, board)


def ornament(w, blocked):
    _courses(w)
    _corners(w, blocked)
    _gable_boards(w)
    _timber(w)
    for o, d in zip(w.openings, w.details, strict=True):
        x, y, r, t = opening_box(o).bounds
        if not d.is_door and y % w.pitch >= 0.32:
            place(w, 54, DecorElementKind.FLOWER_BOX, shapely.box(x, y - 0.31, r, y - 0.09))
