"""Свет и оборудование. Тип крепления задаёт форму, номер каталога — прибор."""

import shapely

from lume.compiler.ornament import place
from lume.contracts import AttachedKind, DecorElementKind


def _pair(w):
    door = w.main
    a = door.offset_m
    b = a + door.width_m
    lights = [shapely.box(x - 0.065, 1.52, x + 0.065, 1.82) for x in (a - 0.32, b + 0.32)]
    if not all(w.body.covers(p) and w.occupied.intersection(p).area == 0 for p in lights):
        w.reject(136, door.opening_id, "Нет двух свободных мест у входа")
        return
    for p in lights:
        place(w, 136, DecorElementKind.CORBEL_BRACKET, p)


def _entry(w):
    o = w.main
    center = o.offset_m + o.width_m / 2
    levels = {71: 1.97, 72: 0.85, 73: 1.26, 182: 2.24, 183: 0.54}
    for n in (71, 72, 73, 133, 134, 135, 182, 183):
        x = o.offset_m + o.width_m + 0.23
        z = levels[n] if n in levels else 1.6
        place(w, n, DecorElementKind.FRIEZE_PANEL, shapely.box(x, z, x + 0.17, z + 0.14))
    if 136 in w.ids:
        _pair(w)
    if any(v.kind is AttachedKind.CANOPY for v in w.volumes):
        z = o.height_m + 0.14
        place(
            w,
            137,
            DecorElementKind.CORBEL_BRACKET,
            shapely.box(center - 0.06, z, center + 0.06, z + 0.1),
        )
    place(
        w,
        139,
        DecorElementKind.FRIEZE_PANEL,
        shapely.box(center - 0.09, -0.26, center + 0.09, -0.19),
    )


def _service(w):
    for n in (178, 177, 183, 182):
        if n not in w.ids:
            continue
        for j in range(int(w.width * 2)):
            x = 0.15 + j * 0.5
            panel = shapely.box(x, 2.25, x + 0.74, 2.72)
            if w.body.covers(panel) and place(w, n, DecorElementKind.FRIEZE_PANEL, panel):
                break


def fixtures(w):
    if w.main:
        _entry(w)
        _path_lights(w)
    else:
        _service(w)
    if w.gable.area:
        x, y = w.gable.centroid.coords[0]
        grille = shapely.box(x - 0.18, y - 0.13, x + 0.18, y + 0.13)
        if w.gable.covers(grille):
            place(w, 179, DecorElementKind.FRIEZE_PANEL, grille)
    for n, z in ((138, w.height - 0.24), (142, w.height - 0.36), (143, -0.36), (180, -0.29)):
        if n in w.ids and z >= -w.clearance:
            _row(w, n, z)
    for v in w.volumes:
        if v.kind in (AttachedKind.VERANDA, AttachedKind.TERRACE_DECK):
            x = v.offset_m + 0.1
            place(w, 140, DecorElementKind.CORBEL_BRACKET, shapely.box(x, 1.6, x + 0.12, 1.82))


def _row(w, n, z):
    for j in range(int(w.width / 1.5)):
        x = 0.55 + j * 1.5
        width = 0.85 if n == 142 else 0.2
        place(w, n, DecorElementKind.FRIEZE_PANEL, shapely.box(x, z, x + width, z + 0.09))


def _path_lights(w):
    center = w.main.offset_m + w.main.width_m / 2
    for side in (-1, 1):
        a = center + side * (w.main.width_m / 2 + 0.24)
        place(w, 141, DecorElementKind.CORBEL_BRACKET, shapely.box(a, -0.38, a + 0.09, -0.02))
    for o in w.openings:
        a = o.offset_m + 0.1
        z = o.sill_m + o.height_m + 0.12
        place(w, 144, DecorElementKind.FRIEZE_PANEL, shapely.box(a, z, a + 0.18, z + 0.08))
