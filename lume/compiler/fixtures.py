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
        place(w, 136, DecorElementKind.LIGHT_FIXTURE, p)


def _mount(w, n, size):
    width, bottom, height = size
    if n not in w.ids:
        return
    door = w.main
    fixture = DecorElementKind.LIGHT_FIXTURE if n == 133 else DecorElementKind.EQUIPMENT
    # Ящик слева, кнопка со стороны замка. Второй простенок запасной.
    for sign in (-1, 1) if n in (71, 72) else (1, -1):
        edge = door.offset_m + (door.width_m if sign == 1 else 0)
        for gap in (0.22, 0.16, 0.1, 0.32):
            a = edge + sign * gap
            shape = shapely.box(a, bottom, a + sign * width, bottom + height)
            clear = shape.buffer(0.035)
            if w.body.covers(clear) and w.occupied.disjoint(clear) and place(w, n, fixture, shape):
                return
    w.reject(n, door.opening_id, "Нет свободного простенка рядом с входом")


def _entry(w):
    o = w.main
    center = o.offset_m + o.width_m / 2
    _mount(w, 73, (0.09, 1.24, 0.2))
    _mount(w, 72, (0.34, 1.08, 0.29))
    _mount(w, 133, (0.18, 1.64, 0.36))
    _mount(w, 71, (0.285, 1.56, 0.155))
    levels = {182: 2.24, 183: 0.54}
    for n in (134, 135, 182, 183):
        x = o.offset_m + o.width_m + 0.23
        z = levels[n] if n in levels else 1.6
        kind = DecorElementKind.LIGHT_FIXTURE if n in (134, 135) else DecorElementKind.EQUIPMENT
        place(w, n, kind, shapely.box(x, z, x + 0.17, z + 0.14))
    if 136 in w.ids:
        _pair(w)
    if any(v.kind is AttachedKind.CANOPY for v in w.volumes):
        z = o.height_m + 0.14
        place(
            w,
            137,
            DecorElementKind.LIGHT_FIXTURE,
            shapely.box(center - 0.06, z, center + 0.06, z + 0.1),
        )
    place(
        w,
        139,
        DecorElementKind.LIGHT_FIXTURE,
        shapely.box(center - 0.09, -0.26, center + 0.09, -0.19),
    )


def _service(w):
    for n in (178, 177, 183, 182):
        if n not in w.ids:
            continue
        for j in range(int(w.width * 2)):
            x = 0.15 + j * 0.5
            panel = shapely.box(x, 2.25, x + 0.74, 2.72)
            if w.body.covers(panel) and place(w, n, DecorElementKind.EQUIPMENT, panel):
                break


def _select_entry(w):
    if w.recipe.options.house_number is not None:
        w.structural(71)
    if w.recipe.options.entry_equipment:
        # Комплектация витрины не является свидетельством исторического стиля.
        for n in (72, 73):
            w.structural(n)
        if not w.choose(134, 135, 136):
            w.structural(133)


def fixtures(w):
    if w.main:
        _select_entry(w)
        _entry(w)
    else:
        _service(w)
    if w.gable.area:
        x, y = w.gable.centroid.coords[0]
        grille = shapely.box(x - 0.18, y - 0.13, x + 0.18, y + 0.13)
        if w.gable.covers(grille):
            place(w, 179, DecorElementKind.EQUIPMENT, grille)
    for n, z in ((138, w.height - 0.24), (142, w.height - 0.36), (143, -0.36), (180, -0.29)):
        if n in w.ids and z >= -w.clearance:
            _row(w, n, z)
    for v in w.volumes:
        if v.kind in (AttachedKind.VERANDA, AttachedKind.TERRACE_DECK):
            x = v.offset_m + 0.1
            place(w, 140, DecorElementKind.LIGHT_FIXTURE, shapely.box(x, 1.6, x + 0.12, 1.82))


def _row(w, n, z):
    for j in range(int(w.width / 1.5)):
        x = 0.55 + j * 1.5
        width = 0.85 if n == 142 else 0.2
        kind = DecorElementKind.EQUIPMENT if n == 180 else DecorElementKind.LIGHT_FIXTURE
        place(w, n, kind, shapely.box(x, z, x + width, z + 0.09))
