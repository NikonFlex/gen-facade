"""Метрические слои SVG в системе координат развёртки."""

from math import ceil
from xml.etree import ElementTree

from lume.contracts import AttachedKind, PedimentKind, RoofKind, WallZoneRole


def color(c):
    return f"oklch({c.lightness} {c.chroma} {c.hue_deg})"


def _rect(group, box, paint, role):
    x, y, width, height = box
    ElementTree.SubElement(
        group,
        "rect",
        {"data-part": role},
        x=str(x),
        y=str(y),
        width=str(width),
        height=str(height),
        fill=color(paint),
    )


def layers(group, details, wall):
    for entries, key in (
        (details.finish_zones, "data-zone"),
        (details.decor_placements, "data-decor"),
    ):
        for part in entries:
            if part.wall_id != wall:
                continue
            attrs = {key: part.role if key == "data-zone" else part.kind}
            if key == "data-decor":
                attrs["data-catalog"] = str(part.catalog_item_id)
            pts = " ".join(f"{p.x},{p.y}" for p in part.polygon_m)
            ElementTree.SubElement(group, "polygon", attrs, points=pts, fill=color(part.color))


def _hood(group, o, d):
    x = o.offset_m - d.casing_width_m
    y = o.sill_m + o.height_m + d.casing_width_m
    width = o.width_m + 2 * d.casing_width_m
    h = d.pediment_rise_m
    path = f"M{x} {y}h{width}v{h}h{-width}Z"
    if d.pediment_kind is PedimentKind.TRIANGULAR:
        path = f"M{x} {y}h{width}l{-width / 2} {h}Z"
    if d.pediment_kind is PedimentKind.SEGMENTAL_ARCH:
        path = f"M{x} {y}q{width / 2} {2 * h} {width} 0Z"
    ElementTree.SubElement(
        group, "path", {"data-part": d.pediment_kind}, d=path, fill=color(d.trim_color)
    )


def surround(group, o, d):
    x, y, width, h = o.offset_m, o.sill_m, o.width_m, o.height_m
    c = d.casing_width_m
    leaf = d.shutter_leaf_width_m
    if c and d.head_profile_m:
        rim = " ".join(f"{p.x},{p.y}" for p in d.head_profile_m)
        ElementTree.SubElement(
            group,
            "polyline",
            points=f"{x},{y} {rim} {x + width},{y}",
            stroke=color(d.trim_color),
            fill="none",
            **{"stroke-width": str(2 * c), "data-part": d.trim_kind},
        )
    elif c:
        _rect(group, (x - c, y, width + 2 * c, h + c), d.trim_color, d.trim_kind)
    if leaf:
        for a in (x - c - leaf, x + width + c):
            _rect(group, (a, y, leaf, h), d.shutter_color, d.shutter_kind)
    if d.pediment_rise_m:
        _hood(group, o, d)
    if d.sill_thickness_m:
        t = d.sill_thickness_m
        _rect(group, (x - c, y - t, width + 2 * c, t), d.trim_color, "sill")


def window_clip(group, o, d):
    if not d.head_profile_m:
        return f"url(#{d.shape})"
    name = f"head-{o.opening_id}"
    clip = ElementTree.SubElement(group, "clipPath", id=name)
    x, y = o.offset_m, o.sill_m
    rim = " ".join(f"{p.x},{p.y}" for p in reversed(d.head_profile_m))
    ElementTree.SubElement(clip, "polygon", points=f"{x},{y} {x + o.width_m},{y} {rim}")
    return f"url(#{name})"


def glazing(group, o, d, clip):
    frame = ElementTree.SubElement(group, "g", {"clip-path": clip})
    x, y, width, h = o.offset_m, o.sill_m, o.width_m, o.height_m
    c = d.frame_width_m
    cols = d.sash_count * d.muntin_cols
    for j in range(cols + 1):
        a = x + (width - c) * j / cols
        thickness = c if j % d.muntin_cols == 0 else c / 3
        _rect(frame, (a, y, thickness, h), d.frame_color, "mullion")
    for j in range(d.muntin_rows + int(not d.head_profile_m)):
        b = y + (h - c) * j / d.muntin_rows
        _rect(frame, (x, b, width, c if j in (0, d.muntin_rows) else c / 3), d.frame_color, "rail")
    if d.head_profile_m:
        points = " ".join(f"{p.x},{p.y}" for p in d.head_profile_m)
        ElementTree.SubElement(
            frame,
            "polyline",
            points=points,
            fill="none",
            stroke=color(d.frame_color),
            **{"stroke-width": str(2 * c)},
        )
    if d.has_transom:
        _rect(frame, (x, y + h - 0.32, width, c), d.frame_color, "transom")
    if d.has_sidelights:
        for a in (x + 0.25, x + width - 0.25):
            _rect(frame, (a, y, c, h), d.frame_color, "sidelight")


def attached(group, details, wall):
    for v in details.attached_volumes:
        if v.wall_id == wall:
            sub = ElementTree.SubElement(group, "g", {"data-attached": v.kind})
            _structure(sub, v)
            _steps(sub, v, details)


def _structure(sub, v):
    x, y, width = v.offset_m, v.floor_z_m, v.width_m
    h = v.top_z_m - y
    if v.kind in (AttachedKind.DORMER_GABLE, AttachedKind.DORMER_SHED):
        _rect(sub, (x, y, width, h * 0.75), v.primary_color, "dormer")
        _rect(sub, (x + 0.18, y + 0.1, width - 0.36, h * 0.5), v.trim_color, "glazing")
    else:
        _rect(sub, (x, y - 0.08, width, 0.08), v.trim_color, "deck")
    for i in range(v.column_count):
        a = x + i * (width - 0.12) / max(1, v.column_count - 1)
        _rect(sub, (a, y, 0.12, h), v.trim_color, v.column_kind)
    if v.railing_height_m:
        _railing(sub, v)
    if v.roof_kind is RoofKind.GABLE:
        path = f"M{x} {y + h * 0.75}l{width / 2} {h * 0.25}l{width / 2} {-h * 0.25}Z"
        ElementTree.SubElement(sub, "path", d=path, fill=color(v.trim_color))
    elif v.kind in (AttachedKind.CANOPY, AttachedKind.VERANDA, AttachedKind.DORMER_SHED):
        _rect(sub, (x, v.top_z_m - 0.12, width, 0.12), v.trim_color, "roof")


def _steps(sub, v, details):
    if v.step_count:
        base = next(
            z
            for z in details.finish_zones
            if z.wall_id == v.wall_id and z.role is WallZoneRole.PLINTH
        )
        center = v.offset_m + v.width_m / 2
        knots = base.polygon_m
        a, b = next((a, b) for a, b in zip(knots, knots[1:], strict=False) if a.x <= center < b.x)
        rise = -(a.y + (b.y - a.y) * (center - a.x) / (b.x - a.x)) / v.step_count
        for j in range(v.step_count):
            width = v.width_m * (0.65 + 0.35 * j / v.step_count)
            _rect(
                sub,
                (center - width / 2, -rise * (j + 1), width, rise - 0.006),
                v.primary_color,
                "step",
            )


def bounds(details):
    surfaces = (*details.finish_zones, *details.decor_placements)
    heights = [p.y for s in surfaces for p in s.polygon_m]
    heights.extend(v.top_z_m for v in details.attached_volumes)
    return max(heights), min(-0.5, min(heights))


def glass(accent, frame):
    # Отражение неба отличает стекло от переплёта даже при одинаковых цветах палитры.
    light = 0.34 if frame.lightness > 0.55 else 0.78
    return f"oklch({light} {min(0.06, accent.chroma)} {accent.hue_deg})"


def _railing(sub, v):
    x, y, width = v.offset_m, v.floor_z_m, v.width_m
    runs = (
        [(x, width)]
        if v.kind is AttachedKind.BALCONY
        else [(x, width * 0.2), (x + 0.8 * width, width * 0.2)]
    )
    for a, length in runs:
        count = ceil(length / 0.16)
        for i in range(count + 1):
            post = a + i * (length - 0.035) / count
            _rect(sub, (post, y, 0.035, v.railing_height_m), v.trim_color, v.railing_kind)
        _rect(sub, (a, y + v.railing_height_m - 0.06, length, 0.06), v.trim_color, v.railing_kind)
