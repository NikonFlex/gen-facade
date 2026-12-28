"""Общий набор слоёв фасада для листа и объёмной модели."""

from math import ceil

from shapely import LineString, Point, Polygon, box

from lume.cad import joinery, ornament, roof
from lume.cad.layers import Layer, polygon, texture
from lume.cad.model import Lighting, eave_z
from lume.cad.palette import LIGHT, METAL, ROOF, WALL, shade, srgb
from lume.contracts.detailing import StackPlacement3D, WallZoneRole
from lume.contracts.enums import MaterialKind
from lume.contracts.inputs import OklchColor, Point2D


def stacks(sheet, data):
    explicit = data.details.roof_stacks_3d if data.details else ()
    yield from explicit
    for s in sheet.roof_stacks:
        if s.stack_id not in {p.stack_id for p in explicit}:
            x, y, z = data.stack_bases[s.stack_id]
            yield StackPlacement3D(
                stack_id=s.stack_id,
                kind=s.kind,
                center_xy_m=Point2D(x=x, y=y),
                base_z_m=z,
                width_m=data.stack_width_m,
                depth_m=data.stack_width_m,
                height_above_roof_m=s.height_above_roof_m,
                has_cap=bool(data.details or data.yard),
                material=MaterialKind.METAL_PANEL,
                color=OklchColor(lightness=0.52, chroma=0.03, hue_deg=235),
            )


def chimney(s, center, width):
    x, y = center - width / 2, s.base_z_m
    u, v = x + width, y + s.height_above_roof_m
    key = "stack:" + s.stack_id
    p = s.depth_m / 2
    yield Layer(
        key, "stack", box(x, y, u, v), srgb(s.color), p, 2 * p, s.material, texture(s.material)
    )
    if s.has_flashing:
        foot = Polygon([(x - 0.12, y - 0.08), (u + 0.12, y - 0.08), (u, y + 0.18), (x, y + 0.18)])
        yield Layer(key + ":flashing", "flashing", foot, METAL, p + 0.07, 2 * p + 0.14)
    if s.has_cap:
        cap = Polygon(
            [
                (x - 0.11, v),
                (u + 0.11, v),
                (u + 0.11, v + 0.06),
                (center, v + 0.24),
                (x - 0.11, v + 0.06),
            ]
        )
        yield Layer(key + ":cap", "cap", cap, METAL, p + 0.09, 2 * p + 0.18)


def cuts(view, data):
    details = {d.opening_id: d for d in data.details.opening_details} if data.details else {}
    for h in view.holes:
        d = details[h.opening_id] if h.opening_id in details else None
        yield h, joinery.contour(h, d), d


def _wall_span(view, data):
    key = view.record.wall_id
    return key, view.record.width_m, eave_z(key, view.record.height_m, data.plan)


def finishes(view, data):
    key, w, h = _wall_span(view, data)
    detail = data.details
    zones = [z for z in detail.finish_zones if z.wall_id == key] if detail else []
    color = srgb(zones[0].color) if zones else WALL
    field = roof.gable(view, data)
    yield Layer(
        "wall:" + key,
        "wall",
        box(0, 0, w, h),
        color,
        0,
        data.wall_thickness_m,
        MaterialKind.PLASTER,
    )
    yield Layer("gable:" + key, "gable", field, color, 0, data.wall_thickness_m)
    yield plinth_layer(view, detail)
    yield from finishes_by_zone(zones)
    yield Layer("shadow:" + key, "shadow", box(0, h - 0.19, w, h), shade(color, 0.74), 0.012, 0.003)


def finishes_by_zone(zones):
    for z in zones:
        grid = z.pitch_m, z.orientation, z.corner_phase_m
        yield Layer(
            "finish:" + z.zone_id,
            z.role,
            polygon(z.polygon_m),
            srgb(z.color),
            0.010 if z.role is WallZoneRole.ACCENT_BAND else 0.005,
            0.005,
            z.material,
            grid,
        )


def plinth_layer(view, detail):
    key, w = view.record.wall_id, view.record.width_m
    plinth = Polygon([*view.traces.plinth, (w, 0), (0, 0)])
    mat = detail.plinth_material if detail else MaterialKind.NATURAL_STONE
    return Layer(
        "plinth:" + key,
        "plinth",
        plinth,
        srgb(detail.plinth_color) if detail else ROOF,
        0.03,
        0.03,
        mat,
        texture(mat),
    )


def hardware(view, data, night, ground):
    key, w, h = _wall_span(view, data)
    # Ставим доску под наружной кромкой свеса этой стены.
    x, y, _ = view.point(w / 2, h, -0.28)
    dx, dy = view.direction()
    planes = roof.groups(data.roof_triangles)
    slopes = [
        ((k - nx * x - ny * y) / nz, nx * dy - ny * dx)
        for (nx, ny, nz, k), faces in planes
        if nz and any(Polygon(tri).intersects(Point(x, y)) for tri in faces)
    ]
    level, descent = min(slopes, default=(h, 0))
    h = min(h, level) - 0.03

    yield Layer(
        "fascia:" + key, "fascia", box(-0.15, h - 0.11, w + 0.15, h + 0.025), METAL, 0.28, 0.28
    )
    if descent > 0 or all(normal[2] == 1 for normal, _ in planes):
        finish = data.details.drain_color if data.details else None
        color = srgb(finish) if finish else METAL
        yield from drains(view, key, h, ground, color)
        yield from _gutter(key, w, h, color)
    if view.traces.snow_guard and descent > 0:
        yield _snow_guard(view, key, h)
    if night:
        yield Layer("eave:" + key, "light", box(0, h - 0.17, w, h - 0.14), LIGHT, 0.29, 0.03)


def _gutter(key, w, h, color):
    yield Layer(
        "gutter:" + key,
        "gutter",
        box(-0.16, h - 0.14, w + 0.16, h - 0.07),
        color,
        0.35,
        0.1,
        MaterialKind.METAL_PANEL,
    )


def _snow_guard(view, key, h):
    guard = LineString(view.traces.snow_guard).buffer(0.026, quad_segs=2)
    left, right = view.traces.snow_guard
    count = max(1, ceil((right[0] - left[0]) / 1.5))
    for i in range(count + 1):
        x = left[0] + (right[0] - left[0]) * i / count
        guard |= box(x - 0.017, h, x + 0.017, left[1])
    return Layer("guard:" + key, "snow_guard", guard, METAL, 0.05, 0.05, MaterialKind.METAL_PANEL)


def facade(view, data):
    for _, layer in facade_layers(view, data):
        yield layer


def _group(name, layers):
    for layer in layers:
        yield name, layer


def _surface(view, ground):
    if ground is None:
        return None

    def surface(s, depth):
        return ground(*view.point(s, 0, -depth)[:2])

    return surface


def facade_layers(view, data, ground=None):
    night = data.lighting_mode != Lighting.DAY
    key = view.record.wall_id
    if data.details:
        for item in data.details.decor_placements:
            if item.wall_id == key:
                yield from _group("decor", ornament.ornament(item, night))
    joinery_layers = []
    for hole, cut, d in cuts(view, data):
        joinery_layers.extend(joinery.components(hole, cut, d, data))
    yield from _group("opening", joinery_layers)
    yield from _group("roof", hardware(view, data, night, ground))
    if data.details:
        for a in data.details.attached_volumes:
            if a.wall_id == key:
                grade = next(
                    z for s, z in reversed(view.traces.plinth) if s <= a.offset_m + a.width_m / 2
                )
                yield from _group(
                    "decor",
                    ornament.attached(
                        a,
                        grade,
                        night,
                        data.details.style_profile_id,
                        _surface(view, ground),
                        next((o for o in view.holes if o.opening_id == a.anchor_opening_id), None),
                        joinery_layers,
                    ),
                )


def drains(view, key, h, ground, color):
    x, z = view.traces.drain[-1]
    if ground is not None:
        z = ground(*view.point(x + 0.15, 0, -0.16)[:2])
    pipe = LineString([(x, h), (x, z + 0.23), (x + 0.15, z + 0.15)]).buffer(0.052, quad_segs=3)
    yield Layer("drain:" + key, "drain", pipe, color, 0.16, 0.1, MaterialKind.METAL_PANEL)
    for i in range(1, 4):
        t = z + (h - z) * i / 4
        yield Layer(
            f"drain:{key}:clamp:{i}",
            "clamp",
            box(x - 0.08, t, x + 0.08, t + 0.055),
            color,
            0.18,
            0.18,
            MaterialKind.METAL_PANEL,
        )
    funnel = Polygon([(x - 0.14, h), (x + 0.14, h), (x + 0.05, h - 0.23), (x - 0.05, h - 0.23)])
    yield Layer("funnel:" + key, "funnel", funnel, color, 0.33, 0.29, MaterialKind.METAL_PANEL)
