"""Чистый векторный SVG-рендерер фасадов для Блока 5 (gf#862)."""

from .data import FacadeGeom, OpeningKind, WallGeom


def _render_wall_svg(
    wall_x: float,
    wall_y: float,
    scale: float,
    wall: WallGeom,
    plinth_m: float,
) -> list[str]:
    w_px = wall.length_m * scale
    h_px = wall.height_m * scale
    plinth_px = min(plinth_m, wall.height_m) * scale
    out = [
        f'<rect x="{wall_x:.1f}" y="{wall_y:.1f}" width="{w_px:.1f}" height="{h_px:.1f}" '
        'fill="#f1f5f9" stroke="#334155" stroke-width="1.5"/>',
        f'<rect x="{wall_x:.1f}" y="{wall_y + h_px - plinth_px:.1f}" width="{w_px:.1f}" '
        f'height="{plinth_px:.1f}" fill="#cbd5e1" opacity="0.7"/>',
    ]
    heads = [o.y_m + o.h_m for o in wall.openings if o.cls == OpeningKind.WINDOW]
    if heads:
        ref_head = max(heads)
        hy = wall_y + (wall.height_m - ref_head) * scale
        out.append(
            f'<line x1="{wall_x:.1f}" y1="{hy:.1f}" x2="{wall_x + w_px:.1f}" y2="{hy:.1f}" '
            'stroke="#ef4444" stroke-dasharray="4,3" stroke-width="1"/>'
        )
    for o in wall.openings:
        ox = wall_x + o.x_m * scale
        oy = wall_y + (wall.height_m - (o.y_m + o.h_m)) * scale
        ow = max(o.w_m * scale, 2.0)
        oh = max(o.h_m * scale, 2.0)
        fill = "#bae6fd" if o.cls == OpeningKind.WINDOW else "#d6c5b3"
        stroke = "#0369a1" if o.cls == OpeningKind.WINDOW else "#78350f"
        out.append(
            f'<rect x="{ox:.1f}" y="{oy:.1f}" width="{ow:.1f}" height="{oh:.1f}" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="1.2"/>'
        )
    return out


def render_comparison_svg(title: str, panels: list[tuple[str, FacadeGeom, float]]) -> str:
    """Строит сравнительный SVG: несколько вариантов фасада с пунктирной линией верха окон."""
    scale = 24.0
    row_h = 140.0
    max_w = max(
        (sum(w.length_m * scale + 20.0 for w in geom.walls) for _, geom, _ in panels),
        default=400.0,
    )
    width = max(760.0, max_w + 48.0)
    height = 56.0 + row_h * max(len(panels), 1)
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.0f}" height="{height:.0f}" '
        f'viewBox="0 0 {width:.0f} {height:.0f}">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        f'<text x="20" y="32" font-family="sans-serif" font-size="16" '
        f'font-weight="700" fill="#0f172a">{title}</text>',
    ]
    for idx, (label, geom, score) in enumerate(panels):
        y0 = 56.0 + idx * row_h
        lines.append(
            f'<text x="20" y="{y0 + 16:.1f}" font-family="monospace" font-size="12" fill="#334155">'
            f"{label} · score={score:.3f}</text>"
        )
        cx = 20.0
        for wall in geom.walls:
            lines.extend(_render_wall_svg(cx, y0 + 26.0, scale, wall, geom.plinth_m))
            cx += wall.length_m * scale + 20.0
    lines.append("</svg>")
    return "\n".join(lines)
