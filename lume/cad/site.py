"""План участка. В пакете линии кровли получаем из фактической оболочки."""

from dataclasses import dataclass
from itertools import pairwise
from math import cos, pi, radians, sin

import numpy
import shapely
from shapely import LineString, Point, Polygon, box
from shapely.affinity import translate

from lume.cad import drawing, palette, roof
from lume.cad.layers import PAVING_DEPTH, Layer, polygon, texture
from lume.cad.model import Lighting
from lume.contracts.detailing import FacadeDetailPlan
from lume.contracts.enums import FoliageKind, MaterialKind, RoofKind
from lume.contracts.inputs import PlanIR
from lume.contracts.results import FacadeSheet
from lume.contracts.yard import VehicleAccess, YardLayout, YardZoneKind

COLORS = dict(
    zip(
        YardZoneKind,
        (
            "#d3ae86",
            "#e2d6c6",
            "#cbc9bf",
            "#b4b4af",
            "#aaaeb2",
            "#b4cb8f",
            "#82985e",
            "#a88471",
            "#94877a",
            "#d9cdb9",
            "#795539",
            "#9b734d",
        ),
        strict=True,
    )
)


def path(points):
    return [(p.x, p.y) for p in points]


def gradient(yard):
    samples = yard.site.terrain_samples
    x, y, u, v = polygon(yard.site.parcel_polygon).bounds
    if len(samples) >= 3:
        matrix = [[p.x, p.y, 1] for p in samples]
        a, b, _ = numpy.linalg.lstsq(matrix, [p.z for p in samples], rcond=None)[0]
        return float(a), float(b)
    return 0.0, -yard.slope_drop_m / (v - y)


def fences(yard):
    points = path(yard.site.fence_segments)
    openings = shapely.union_all(
        [
            polygon(f.polygon_m).buffer(0.08)
            for f in yard.features
            if f.kind in (YardZoneKind.GATE, YardZoneKind.WICKET)
        ]
    )
    for i, (a, b) in enumerate(pairwise(points)):
        axis = LineString([a, b])
        line = axis.buffer(0.05, cap_style="square") - openings
        yield axis, Layer(f"yard:fence:{i}", "fence", line, palette.WOOD, 0, 1.35)


def paving(yard, mode):
    for f in yard.features:
        k = f.kind
        key = "yard:" + f.feature_id
        shape = polygon(f.polygon_m)
        yield paving_layer(f, key, shape)
        x, y, u, v = shape.bounds
        if k is YardZoneKind.WALKWAY and mode != Lighting.DAY:
            for j in range(4):
                bulb = Point(x, y + (j + 0.5) * (v - y) / 4).buffer(0.11)
                yield Layer(f"{key}:lamp:{j}", "light", bulb, palette.LIGHT, f.elevation_z_m, 0.45)


@dataclass(frozen=True, kw_only=True)
class PavingLayer(Layer):
    step_count: int


def carport(layer, yard):
    if layer.kind is YardZoneKind.PARKING_PAD and yard.vehicle_access is VehicleAccess.CARPORT:
        return Layer(
            layer.name + ":canopy",
            "carport_roof",
            layer.shape,
            palette.METAL,
            depth=2.9,
            attrs={"opacity": ".65"},
        )


def features(yard, mode):
    for layer in paving(yard, mode):
        yield layer
        if canopy := carport(layer, yard):
            yield canopy
        if layer.kind is YardZoneKind.GARDEN_STEPS:
            x, y, u, v = layer.shape.bounds
            count = layer.step_count
            for i in range(1, count):
                z = y + i * (v - y) / count
                yield Layer(
                    f"{layer.name}:{i}",
                    "tread",
                    box(x, z, u, z + 0.045) & layer.shape,
                    palette.METAL,
                )
    for _, layer in fences(yard):
        yield layer


def planting(tree):
    key = "tree:" + tree.tree_id
    pos = tree.position
    r = tree.crown_radius_m
    conifer = tree.foliage_kind is FoliageKind.CONIFER
    radii = (1, 0.59) if conifer else (0.88, 0.98, 1, 0.97)
    ring = [
        (
            pos.x + r * radii[i % len(radii)] * cos(pi * i / 24),
            pos.y + r * radii[i % len(radii)] * sin(pi * i / 24),
        )
        for i in range(48)
    ]
    crown = Polygon(ring)
    yield Layer(
        key + ":shadow",
        "shadow",
        translate(crown, 0.45 * r, -0.4 * r),
        "#384531",
        attrs={"opacity": ".24"},
    )
    yield Layer(key, tree.foliage_kind, crown, "#427260" if conifer else "#91b663")
    yield Layer(
        key + ":trunk", "trunk", Point(pos.x, pos.y).buffer(0.13, quad_segs=3), palette.WOOD
    )


def line(panel, plot, coords, style):
    kind, color, width, dash = style
    attrs = drawing.metadata(f"yard:{kind}:{len(panel.strokes)}", kind, "ink")
    if dash:
        attrs["stroke-dasharray"] = dash
    panel.strokes.append(drawing.Stroke(plot.path(coords), attrs=attrs, ink=color, width=width))


def boundaries(panel, plot, yard):
    site = yard.site
    parcel = polygon(site.parcel_polygon)
    street = path(site.street_red_line)
    setback = parcel.buffer(-site.neighbor_setback_m)
    if len(street) >= 2:
        setback -= LineString(street).buffer(site.street_setback_m)

    for part in shapely.get_parts(setback):
        line(panel, plot, part.exterior.coords, ("setback", "#8d654a", 0.35, "6 2 1 2"))
    a, b = gradient(yard)
    if a or b:
        x, y = parcel.centroid.coords[0]
        size = parcel.length
        norm = (a * a + b * b) ** 0.5
        for i in range(-int(size * norm * 2), int(size * norm * 2) + 1):
            s, t = x + a * i * 0.25 / norm**2, y + b * i * 0.25 / norm**2
            dx, dy = b * size / norm, -a * size / norm
            cut = parcel & LineString([(s - dx, t - dy), (s + dx, t + dy)])
            for edge in shapely.get_parts(cut):
                line(panel, plot, edge.coords, ("contour", "#99a578", 0.25, ""))


def schematic(yard, plan, kind):
    outline = polygon(yard.house_footprint_m).buffer(0.4, join_style="mitre")
    x, y, u, v = outline.bounds
    h = (y + v) / 2
    hip = kind in (RoofKind.HIP, RoofKind.HALF_HIP)
    inset = min(u - x, v - y) * (0.32 if kind is RoofKind.HIP else 0.15) if hip else 0
    direction = plan.walls[0]
    normal = (0.0, -1.0 if direction.end.x >= direction.start.x else 1.0, 1.0)
    if kind in (RoofKind.FLAT, RoofKind.SHED):
        yield normal, outline
    else:
        yield normal, outline & Polygon([(x, y), (u, y), (u - inset, h), (x + inset, h)])
        yield (0, 1, 1), outline & Polygon([(x, v), (u, v), (u - inset, h), (x + inset, h)])
        if hip:
            yield (-1, 0, 1), outline & Polygon([(x, y), (x, v), (x + inset, h)])
            yield (1, 0, 1), outline & Polygon([(u, y), (u, v), (u - inset, h)])


def footprints(yard, plan, sheet, triangles):
    if triangles:
        for normal, faces in roof.groups(triangles):
            yield normal, shapely.union_all([Polygon([p[:2] for p in tri]) for tri in faces])
    else:
        yield from schematic(yard, plan, sheet.roof_kind)


def roofing(panel, plot, faces, details):
    for i, (normal, shape) in enumerate(faces):
        layer = Layer(
            f"roof:main:{i}",
            "roof",
            shape,
            roof.surface(details, normal),
            material=details.roof_material if details else MaterialKind.STANDING_SEAM,
        )
        drawing.paint(panel, plot, layer, Lighting.DAY)
        dx, dy = normal[:2]
        if (dx or dy) and shape.area:
            x, y = shape.representative_point().coords[0]
            arrow = [
                (x - dx, y - dy),
                (x + dx, y + dy),
                (x + 0.5 * dx + 0.3 * dy, y + 0.5 * dy - 0.3 * dx),
                (x + dx, y + dy),
                (x + 0.5 * dx - 0.3 * dy, y + 0.5 * dy + 0.3 * dx),
            ]
            line(panel, plot, arrow, ("slope", "#ffffff", 0.45, ""))
    if details:
        for stack in details.roof_stacks_3d:
            p = stack.center_xy_m
            w, d = stack.width_m / 2, stack.depth_m / 2
            shape = box(p.x - w, p.y - d, p.x + w, p.y + d)
            symbol = Layer("stack:" + stack.stack_id, "stack", shape, palette.srgb(stack.color))
            drawing.paint(panel, plot, symbol, Lighting.DAY)


def legend(panel, plot, yard):
    opt = next(o for o in yard.candidates if o.option_id == yard.chosen_option_id)
    values = [
        f"солнце   {round(opt.direct_sun_pct, 1):g} %",
        f"путь   {round(opt.path_length_m, 1):g} м",
        f"улица   {round(opt.street_visibility_pct, 1):g} %",
        f"обзор из окон   {round(opt.window_view_pct, 1):g} %",
    ]
    panel.labels.extend(
        [drawing.Label(22, 22, "План участка", 7), drawing.Label(320, 130, "Двор", 6)]
    )
    for i, label in enumerate(values):
        panel.labels.append(drawing.Label(320, 147 + i * 12, label, 4.2))
    angle = radians(yard.site.north_azimuth_deg)
    dx, dy = sin(angle), -cos(angle)
    arrow = (
        (350 + 22 * dx, 72 + 22 * dy),
        (350 + 6 * dy, 72 - 6 * dx),
        (350 - 6 * dy, 72 + 6 * dx),
    )
    panel.strokes.append(
        drawing.Stroke(arrow, palette.METAL, drawing.metadata("north", "north", "ink"))
    )
    panel.labels.append(drawing.Label(348 + 30 * dx, 74 + 30 * dy, "С", 5))
    for j in range(5):
        panel.box(
            (320 + j * plot.scale, 234, plot.scale, 3), palette.METAL if j % 2 == 0 else "#ffffff"
        )
    panel.labels.append(drawing.Label(320, 245, "0", 4))
    panel.labels.append(drawing.Label(317 + 5 * plot.scale, 245, "5 м", 4))


def render(yard, source, details, mode):
    plan, sheet, triangles = source
    parcel = polygon(yard.site.parcel_polygon)
    neighbors = [
        Layer("neighbor:" + n.neighbor_id, "neighbor", polygon(n.footprint), "#d5d3cd")
        for n in yard.site.neighbors
    ]
    x, y, u, v = shapely.union_all([parcel, *[n.shape for n in neighbors]]).bounds
    scale = min(275 / (u - x), 235 / (v - y))
    plot = drawing.Plot(160 - (x + u) * scale / 2, 155 + (v + y) * scale / 2, scale)
    panel = drawing.Panel()
    drawing.paint(panel, plot, Layer("yard:terrain", "parcel", parcel, "#dbe5bc"), mode)
    boundaries(panel, plot, yard)
    for layer in [*neighbors, *features(yard, mode)]:
        drawing.paint(panel, plot, layer, mode)
    for item in neighbors:
        px, py = plot.path((item.shape.representative_point().coords[0],))[0]
        panel.labels.append(drawing.Label(px - 4.5, py + 1, "сосед", 3.2))
    street = path(yard.site.street_red_line)
    if len(street) >= 2:
        line(panel, plot, street, ("street", "#c54032", 0.6, ""))
    roofing(panel, plot, footprints(yard, plan, sheet, triangles), details)
    for a, b, k in roof.seams(triangles):
        line(panel, plot, [a[:2], b[:2]], (k, "#e8e5d6", 0.38, ""))
    for tree in yard.site.trees:
        for layer in planting(tree):
            drawing.paint(panel, plot, layer, mode)
    legend(panel, plot, yard)
    return drawing.svg([panel])


def render_site_plan_svg(
    yard: YardLayout, plan: PlanIR, sheet: FacadeSheet, details: FacadeDetailPlan | None = None
) -> bytes:
    return render(yard, (plan, sheet, ()), details, Lighting.DAY)


def paving_layer(f, key, shape):
    k = f.kind
    height = 1.35 if k in (YardZoneKind.GATE, YardZoneKind.WICKET) else PAVING_DEPTH
    paving = k in (
        YardZoneKind.WALKWAY,
        YardZoneKind.PATIO,
        YardZoneKind.DRIVEWAY,
        YardZoneKind.PARKING_PAD,
        YardZoneKind.APRON,
    )
    return PavingLayer(
        key,
        k,
        shape,
        COLORS[k],
        f.elevation_z_m,
        f.height_m or height,
        f.material,
        texture(f.material) if paving else None,
        step_count=f.step_count,
    )
