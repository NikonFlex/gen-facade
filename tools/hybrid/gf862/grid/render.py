"""Векторная архитектурная отрисовка стен решётки render_walls (gf#862, Блок 1)."""

import math
from html import escape
from typing import Any

from tools.hybrid.gf862.grid.schema import FLOOR_HEIGHT_M, OpeningShape

PX_PER_M = 56.0
MARGIN_LEFT_PX = 96.0
MARGIN_RIGHT_PX = 56.0
MARGIN_TOP_PX = 58.0
WALL_GAP_PX = 96.0
MIN_SHEET_W_PX = 540.0
MIN_SHEET_H_PX = 220.0
PLINTH_H_M = 0.45
CORNICE_H_M = 0.18
SILL_OVERHANG_PX = 4.0
SILL_HEIGHT_PX = 5.0
FRAME_STROKE_PX = 4.0
MIN_PATTERN_PX = 5.0
MAX_PATTERN_PX = 90.0

SHEET_BG = "#f7f5f0"
PAPER_FRAME = "#dfd9cd"
WALL_BASE = "#ede8de"
WALL_STROKE = "#6f695f"
TEXTURE_INK = "#c8bfb0"
PLINTH_FILL = "#9a958b"
PLINTH_STROKE = "#5d5850"
CORNICE_FILL = "#dcd5c8"
BELT_FILL = "#cfc7b8"
FRAME_OUTER = "#4a433b"
FRAME_INNER = "#f2eee6"
GLASS_TOP = "#b9d2e3"
GLASS_BOTTOM = "#6f95ad"
GLASS_GLARE = "#e9f3f9"
MULLION_COLOR = "#4a433b"
REVEAL_SHADOW = "#8a8275"
DIM_INK = "#3f444a"
DIM_MUTED = "#7b7f85"


def _fmt(value: float) -> str:
    return f"{value:.2f}"


def _validate_window(win: dict[str, Any]) -> dict[str, Any]:
    for key in ("x", "y", "w", "h", "floor"):
        if key not in win:
            raise ValueError(f"Window missing required key: {key}")
    x, y, w, h = float(win["x"]), float(win["y"]), float(win["w"]), float(win["h"])
    if not all(math.isfinite(v) for v in (x, y, w, h)) or w <= 0 or h <= 0:
        raise ValueError(f"Invalid window geometry: {win}")
    floor = int(win["floor"])
    if floor < 0:
        raise ValueError(f"Window floor must be >= 0, got {floor}")
    raw_shape = win.get("shape", OpeningShape.RECT)
    shape = OpeningShape(str(raw_shape))
    return {"x": x, "y": y, "w": w, "h": h, "shape": shape, "floor": floor}


def _validate_wall(wall: dict[str, Any], index: int) -> dict[str, Any]:
    length = float(wall["length"])
    floors = int(wall["floors"])
    spacing_mm = float(wall["spacing_mm"])
    if not math.isfinite(length) or length <= 0:
        raise ValueError(f"Wall {index}: length must be > 0, got {length}")
    if floors < 1:
        raise ValueError(f"Wall {index}: floors must be >= 1, got {floors}")
    if not math.isfinite(spacing_mm) or spacing_mm <= 0:
        raise ValueError(f"Wall {index}: spacing_mm must be > 0, got {spacing_mm}")
    windows = [_validate_window(w) for w in wall.get("windows", [])]
    return {
        "index": index,
        "length": length,
        "floors": floors,
        "spacing_mm": spacing_mm,
        "windows": windows,
    }


def _defs_markup(validated: list[dict[str, Any]]) -> str:
    parts = [
        '<linearGradient id="gf-glass" x1="0" y1="0" x2="1" y2="1">',
        f'<stop offset="0%" stop-color="{GLASS_TOP}"/>',
        f'<stop offset="100%" stop-color="{GLASS_BOTTOM}"/>',
        "</linearGradient>",
        '<pattern id="gf-draft" width="28" height="28" patternUnits="userSpaceOnUse">',
        '<path d="M28 0H0V28" fill="none" stroke="#ece8df" stroke-width="0.7"/>',
        "</pattern>",
    ]
    for wall in validated:
        pitch_px = (wall["spacing_mm"] / 1000.0) * PX_PER_M
        step = max(MIN_PATTERN_PX, min(MAX_PATTERN_PX, pitch_px))
        pid = f"gf-tex-{wall['index']}"
        parts.append(
            f'<pattern id="{pid}" width="{_fmt(step)}" height="{_fmt(step)}" '
            f'patternUnits="userSpaceOnUse">'
            f'<rect width="{_fmt(step)}" height="{_fmt(step)}" fill="{WALL_BASE}"/>'
            f'<line x1="0" y1="0" x2="0" y2="{_fmt(step)}" '
            f'stroke="{TEXTURE_INK}" stroke-width="0.9"/>'
            f"</pattern>"
        )
    return f"<defs>{''.join(parts)}</defs>"


def _rect_mullions(x: float, y: float, w: float, h: float) -> str:
    cols = max(1, min(4, round(w / 0.85)))
    rows = 2 if h >= 1.75 else 1
    out: list[str] = []
    for c in range(1, cols):
        mx = x + w * c / cols
        out.append(
            f'<line x1="{_fmt(mx)}" y1="{_fmt(y)}" x2="{_fmt(mx)}" y2="{_fmt(y + h)}" '
            f'stroke="{MULLION_COLOR}" stroke-width="1.6"/>'
        )
    for r in range(1, rows):
        my = y + h * r / rows
        out.append(
            f'<line x1="{_fmt(x)}" y1="{_fmt(my)}" x2="{_fmt(x + w)}" y2="{_fmt(my)}" '
            f'stroke="{MULLION_COLOR}" stroke-width="1.4"/>'
        )
    return "".join(out)


def _draw_rect_window(px: float, py: float, pw: float, ph: float) -> str:
    glare = (
        f'<polygon points="{_fmt(px + 2)},{_fmt(py + ph - 3)} '
        f"{_fmt(px + pw * 0.42)},{_fmt(py + 3)} "
        f"{_fmt(px + pw * 0.60)},{_fmt(py + 3)} "
        f'{_fmt(px + pw * 0.22)},{_fmt(py + ph - 3)}" '
        f'fill="{GLASS_GLARE}" fill-opacity="0.34"/>'
    )
    return (
        f'<rect x="{_fmt(px - 2)}" y="{_fmt(py - 2)}" '
        f'width="{_fmt(pw + 4)}" height="{_fmt(ph + 4)}" '
        f'fill="{REVEAL_SHADOW}" fill-opacity="0.45"/>'
        f'<rect x="{_fmt(px)}" y="{_fmt(py)}" width="{_fmt(pw)}" height="{_fmt(ph)}" '
        f'fill="url(#gf-glass)" stroke="{FRAME_OUTER}" stroke-width="{_fmt(FRAME_STROKE_PX)}"/>'
        f"{glare}"
        f"{_rect_mullions(px, py, pw, ph)}"
        f'<rect x="{_fmt(px - SILL_OVERHANG_PX)}" y="{_fmt(py + ph - 1)}" '
        f'width="{_fmt(pw + 2 * SILL_OVERHANG_PX)}" height="{_fmt(SILL_HEIGHT_PX)}" '
        f'fill="{FRAME_INNER}" stroke="{FRAME_OUTER}" stroke-width="1.1"/>'
    )


def _draw_round_window(px: float, py: float, pw: float, ph: float) -> str:
    cx = px + pw / 2.0
    cy = py + ph / 2.0
    rx = pw / 2.0
    ry = ph / 2.0
    if abs(rx - ry) <= 1.0:
        r = (rx + ry) / 2.0
        body = (
            f'<circle cx="{_fmt(cx)}" cy="{_fmt(cy)}" r="{_fmt(r + 3)}" '
            f'fill="{FRAME_INNER}" stroke="{FRAME_OUTER}" stroke-width="1.3"/>'
            f'<circle cx="{_fmt(cx)}" cy="{_fmt(cy)}" r="{_fmt(r)}" '
            f'fill="url(#gf-glass)" stroke="{FRAME_OUTER}" stroke-width="2.6"/>'
        )
    else:
        body = (
            f'<ellipse cx="{_fmt(cx)}" cy="{_fmt(cy)}" rx="{_fmt(rx + 3)}" ry="{_fmt(ry + 3)}" '
            f'fill="{FRAME_INNER}" stroke="{FRAME_OUTER}" stroke-width="1.3"/>'
            f'<ellipse cx="{_fmt(cx)}" cy="{_fmt(cy)}" rx="{_fmt(rx)}" ry="{_fmt(ry)}" '
            f'fill="url(#gf-glass)" stroke="{FRAME_OUTER}" stroke-width="2.6"/>'
        )
    cross = (
        f'<line x1="{_fmt(cx)}" y1="{_fmt(cy - ry)}" x2="{_fmt(cx)}" y2="{_fmt(cy + ry)}" '
        f'stroke="{MULLION_COLOR}" stroke-width="1.5"/>'
        f'<line x1="{_fmt(cx - rx)}" y1="{_fmt(cy)}" x2="{_fmt(cx + rx)}" y2="{_fmt(cy)}" '
        f'stroke="{MULLION_COLOR}" stroke-width="1.5"/>'
    )
    return body + cross


def _draw_arch_window(px: float, py: float, pw: float, ph: float) -> str:
    radius = min(pw / 2.0, ph * 0.45)
    spring_y = py + radius
    path = (
        f"M{_fmt(px)},{_fmt(py + ph)} "
        f"L{_fmt(px)},{_fmt(spring_y)} "
        f"A{_fmt(pw / 2.0)},{_fmt(radius)} 0 0 1 {_fmt(px + pw)},{_fmt(spring_y)} "
        f"L{_fmt(px + pw)},{_fmt(py + ph)} Z"
    )
    cx = px + pw / 2.0
    return (
        f'<path d="{path}" fill="url(#gf-glass)" stroke="{FRAME_OUTER}" '
        f'stroke-width="{_fmt(FRAME_STROKE_PX)}"/>'
        f'<line x1="{_fmt(cx)}" y1="{_fmt(py)}" x2="{_fmt(cx)}" y2="{_fmt(py + ph)}" '
        f'stroke="{MULLION_COLOR}" stroke-width="1.5"/>'
        f'<line x1="{_fmt(px)}" y1="{_fmt(spring_y)}" x2="{_fmt(px + pw)}" y2="{_fmt(spring_y)}" '
        f'stroke="{MULLION_COLOR}" stroke-width="1.4"/>'
        f'<rect x="{_fmt(px - SILL_OVERHANG_PX)}" y="{_fmt(py + ph - 1)}" '
        f'width="{_fmt(pw + 2 * SILL_OVERHANG_PX)}" height="{_fmt(SILL_HEIGHT_PX)}" '
        f'fill="{FRAME_INNER}" stroke="{FRAME_OUTER}" stroke-width="1.1"/>'
    )


def _draw_slope_window(px: float, py: float, pw: float, ph: float) -> str:
    drop = min(ph * 0.36, 22.0)
    pts = (
        f"{_fmt(px)},{_fmt(py + ph)} "
        f"{_fmt(px)},{_fmt(py + drop)} "
        f"{_fmt(px + pw)},{_fmt(py)} "
        f"{_fmt(px + pw)},{_fmt(py + ph)}"
    )
    cx = px + pw / 2.0
    return (
        f'<polygon points="{pts}" fill="url(#gf-glass)" stroke="{FRAME_OUTER}" '
        f'stroke-width="{_fmt(FRAME_STROKE_PX)}"/>'
        f'<line x1="{_fmt(cx)}" y1="{_fmt(py + drop / 2.0)}" '
        f'x2="{_fmt(cx)}" y2="{_fmt(py + ph)}" stroke="{MULLION_COLOR}" stroke-width="1.5"/>'
        f'<rect x="{_fmt(px - SILL_OVERHANG_PX)}" y="{_fmt(py + ph - 1)}" '
        f'width="{_fmt(pw + 2 * SILL_OVERHANG_PX)}" height="{_fmt(SILL_HEIGHT_PX)}" '
        f'fill="{FRAME_INNER}" stroke="{FRAME_OUTER}" stroke-width="1.1"/>'
    )


def _draw_opening(win: dict[str, Any], ox: float, ground_y: float) -> str:
    px = ox + win["x"] * PX_PER_M
    pw = win["w"] * PX_PER_M
    ph = win["h"] * PX_PER_M
    py = ground_y - (win["y"] + win["h"]) * PX_PER_M
    shape = win["shape"]
    if shape is OpeningShape.ROUND:
        body = _draw_round_window(px, py, pw, ph)
    elif shape is OpeningShape.ARCH:
        body = _draw_arch_window(px, py, pw, ph)
    elif shape is OpeningShape.SLOPE:
        body = _draw_slope_window(px, py, pw, ph)
    else:
        body = _draw_rect_window(px, py, pw, ph)
    label = (
        f'<text x="{_fmt(px + pw / 2.0)}" y="{_fmt(py + ph + 14)}" '
        f'text-anchor="middle" font-size="9" font-family="sans-serif" '
        f'fill="{DIM_MUTED}">{_fmt(win["w"])}×{_fmt(win["h"])}</text>'
    )
    return (
        f'<g data-shape="{shape.value}" data-floor="{win["floor"]}" '
        f'data-x="{win["x"]:.12g}" data-w="{win["w"]:.12g}">{body}{label}</g>'
    )


def _draw_dimensions(wall: dict[str, Any], ox: float, ground_y: float) -> str:
    wall_w = wall["length"] * PX_PER_M
    dim_y = ground_y + 28.0
    parts = [
        f'<line x1="{_fmt(ox)}" y1="{_fmt(dim_y)}" x2="{_fmt(ox + wall_w)}" y2="{_fmt(dim_y)}" '
        f'stroke="{DIM_INK}" stroke-width="1.1"/>',
        f'<line x1="{_fmt(ox)}" y1="{_fmt(dim_y - 5)}" x2="{_fmt(ox)}" y2="{_fmt(dim_y + 5)}" '
        f'stroke="{DIM_INK}" stroke-width="1.1"/>',
        f'<line x1="{_fmt(ox + wall_w)}" y1="{_fmt(dim_y - 5)}" '
        f'x2="{_fmt(ox + wall_w)}" y2="{_fmt(dim_y + 5)}" stroke="{DIM_INK}" stroke-width="1.1"/>',
        f'<text x="{_fmt(ox + wall_w / 2.0)}" y="{_fmt(dim_y + 14)}" text-anchor="middle" '
        f'font-size="11" font-family="sans-serif" fill="{DIM_INK}">'
        f"{_fmt(wall['length'])} m</text>",
    ]
    for fl in range(wall["floors"] + 1):
        fy = ground_y - fl * FLOOR_HEIGHT_M * PX_PER_M
        mark = f"+{_fmt(fl * FLOOR_HEIGHT_M)}"
        parts.append(
            f'<line x1="{_fmt(ox - 28)}" y1="{_fmt(fy)}" x2="{_fmt(ox)}" y2="{_fmt(fy)}" '
            f'stroke="{DIM_MUTED}" stroke-width="0.9" stroke-dasharray="3 2"/>'
            f'<polygon points="{_fmt(ox - 12)},{_fmt(fy)} {_fmt(ox - 18)},{_fmt(fy - 4)} '
            f'{_fmt(ox - 6)},{_fmt(fy - 4)}" fill="none" stroke="{DIM_INK}" stroke-width="0.9"/>'
            f'<text x="{_fmt(ox - 32)}" y="{_fmt(fy + 3)}" text-anchor="end" '
            f'font-size="10" font-family="monospace" fill="{DIM_INK}">{mark}</text>'
        )
    return "".join(parts)


def _draw_wall(wall: dict[str, Any], top_y: float) -> tuple[str, float]:
    wall_w = wall["length"] * PX_PER_M
    wall_h = wall["floors"] * FLOOR_HEIGHT_M * PX_PER_M
    ox = MARGIN_LEFT_PX
    ground_y = top_y + wall_h
    plinth_h = min(wall_h, PLINTH_H_M * PX_PER_M)
    cornice_h = CORNICE_H_M * PX_PER_M
    title = escape(
        f"Wall {wall['index'] + 1} · {_fmt(wall['length'])} m · {wall['floors']}F · "
        f"spacing {wall['spacing_mm']:.0f} mm"
    )
    parts = [
        f'<text x="{_fmt(ox)}" y="{_fmt(top_y - 14)}" font-size="12" font-weight="600" '
        f'font-family="sans-serif" fill="{DIM_INK}">{title}</text>',
        f'<rect x="{_fmt(ox)}" y="{_fmt(top_y)}" width="{_fmt(wall_w)}" height="{_fmt(wall_h)}" '
        f'fill="url(#gf-tex-{wall["index"]})" stroke="{WALL_STROKE}" stroke-width="1.5"/>',
        f'<rect x="{_fmt(ox)}" y="{_fmt(ground_y - plinth_h)}" '
        f'width="{_fmt(wall_w)}" height="{_fmt(plinth_h)}" '
        f'fill="{PLINTH_FILL}" stroke="{PLINTH_STROKE}" stroke-width="1.1"/>',
        f'<rect x="{_fmt(ox - 6)}" y="{_fmt(top_y - cornice_h)}" '
        f'width="{_fmt(wall_w + 12)}" height="{_fmt(cornice_h)}" '
        f'fill="{CORNICE_FILL}" stroke="{WALL_STROKE}" stroke-width="1.2"/>',
        f'<line x1="{_fmt(ox - 24)}" y1="{_fmt(ground_y)}" '
        f'x2="{_fmt(ox + wall_w + 24)}" y2="{_fmt(ground_y)}" '
        f'stroke="{FRAME_OUTER}" stroke-width="2"/>',
    ]
    for fl in range(1, wall["floors"]):
        by = ground_y - fl * FLOOR_HEIGHT_M * PX_PER_M
        parts.append(
            f'<rect x="{_fmt(ox - 2)}" y="{_fmt(by - 3)}" '
            f'width="{_fmt(wall_w + 4)}" height="6" '
            f'fill="{BELT_FILL}" stroke="{WALL_STROKE}" stroke-width="0.7"/>'
        )
    for win in wall["windows"]:
        parts.append(_draw_opening(win, ox, ground_y))
    parts.append(_draw_dimensions(wall, ox, ground_y))
    return f'<g data-wall="{wall["index"]}">{"".join(parts)}</g>', ground_y + WALL_GAP_PX


def render_walls(walls: list[dict[str, Any]]) -> str:
    """Рендерит список стен с окнами, метрической фактурой и размерными линиями в SVG."""
    validated = [_validate_wall(w, i) for i, w in enumerate(walls)]
    max_len = max((w["length"] for w in validated), default=6.0)
    sheet_w = max(MIN_SHEET_W_PX, MARGIN_LEFT_PX + max_len * PX_PER_M + MARGIN_RIGHT_PX)
    cur_y = MARGIN_TOP_PX
    chunks: list[str] = []
    for wall in validated:
        markup, cur_y = _draw_wall(wall, cur_y)
        chunks.append(markup)
    sheet_h = max(MIN_SHEET_H_PX, cur_y - 24.0 if validated else MIN_SHEET_H_PX)
    bg = (
        f'<rect width="{_fmt(sheet_w)}" height="{_fmt(sheet_h)}" fill="{SHEET_BG}"/>'
        f'<rect width="{_fmt(sheet_w)}" height="{_fmt(sheet_h)}" fill="url(#gf-draft)"/>'
        f'<rect x="8" y="8" width="{_fmt(sheet_w - 16)}" height="{_fmt(sheet_h - 16)}" '
        f'fill="none" stroke="{PAPER_FRAME}" stroke-width="1.2"/>'
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{math.ceil(sheet_w)}" height="{math.ceil(sheet_h)}" '
        f'viewBox="0 0 {_fmt(sheet_w)} {_fmt(sheet_h)}">'
        f"{_defs_markup(validated)}{bg}{''.join(chunks)}</svg>"
    )
