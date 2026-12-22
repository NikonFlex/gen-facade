"""Альбомный слайд 16:9 с тремя решениями blind для одного дома GF7 (без JS)."""

from __future__ import annotations

import argparse
import html
import json
import os
from enum import Enum
from pathlib import Path

DEFAULT_DATA = Path("outputs/gf7/web/reference/fine/data.json")
DEFAULT_OUT = Path("outputs/gf7/web/example.html")
DEEP_LINK_BASE = "https://nikusya-vps--8867.getbb.app/reference/fine/"
EPS = 1e-6


class _Goal(Enum):
    LIGHT = "light"
    PRIVACY = "privacy"
    GARDEN = "garden"


class _OpeningKind(Enum):
    WINDOW = "window"


class _WallRole(Enum):
    GARDEN = "garden"


GOAL_ORDER = (_Goal.LIGHT, _Goal.PRIVACY, _Goal.GARDEN)
GOAL_TITLES = {
    _Goal.LIGHT: "Свет в гостиной",
    _Goal.PRIVACY: "Приватность спальни",
    _Goal.GARDEN: "Панорама сада",
}
GOAL_ACCENTS = {
    _Goal.LIGHT: "#b36b28",
    _Goal.PRIVACY: "#3f6573",
    _Goal.GARDEN: "#0a6b60",
}
GOAL_TINTS = {
    _Goal.LIGHT: "#fbf2e7",
    _Goal.PRIVACY: "#ebf1f4",
    _Goal.GARDEN: "#e4f4ee",
}

STYLE = """
@page { size: 1280px 720px; margin: 0; }
* { box-sizing: border-box; }
body {
  margin: 0; background: #e7eeed; color: #142d34;
  font: 13px/1.38 "DejaVu Sans", sans-serif;
}
main {
  width: 1280px; height: 720px; margin: auto; padding: 26px 40px 22px;
  background: #fff; overflow: hidden; display: flex; flex-direction: column;
}
header, footer { display: flex; align-items: center; justify-content: space-between; gap: 18px; }
header, footer {
  font-size: 11px; font-weight: bold; text-transform: uppercase;
  letter-spacing: 0.9px; color: #0c695f;
}
header { border-top: 5px solid #0a6b60; padding-top: 10px; }
h1 { font-size: 29px; letter-spacing: -0.6px; margin: 12px 0 4px; line-height: 1.15; }
.lead { font-size: 14px; color: #365258; margin: 0; }
.cards {
  display: grid; grid-template-columns: repeat(3, 1fr); gap: 20px;
  margin-top: 18px; flex: 1; min-height: 0;
}
.card {
  background: #f7fafa; border: 1px solid #d8e4e2; border-radius: 10px;
  padding: 16px 18px 14px; display: flex; flex-direction: column; gap: 10px;
}
.card-title { font-size: 16px; font-weight: bold; text-decoration: none; display: block; }
.quote {
  font-size: 12.5px; color: #244046; line-height: 1.38; margin: 0;
  min-height: 52px; font-style: italic;
}
.svg-wrap { margin: 2px 0; }
.metric-box {
  background: #fff; border: 1px solid #dce6e4; border-radius: 7px;
  padding: 10px 12px; margin-top: auto;
}
.metric-vals { font-size: 18px; font-weight: bold; color: #10393f; }
.metric-sub { font-size: 11px; color: #4c6469; margin-top: 2px; }
footer {
  border-top: 1px solid #bccbc8; padding-top: 10px; margin-top: 16px;
  font-size: 10.5px; text-transform: none; letter-spacing: 0.1px; font-weight: normal;
  color: #496268;
}
footer b { color: #0b5c53; }
@media print { body { background: #fff; } }
""".strip()


def _write_atomic(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        tmp.write_text(content, encoding="utf-8")
        os.replace(tmp, path)
    except Exception:
        if tmp.exists():
            tmp.unlink()
        raise


def _fmt(val: float, digits: int = 1) -> str:
    return f"{val:.{digits}f}".replace(".", ",").replace("-", "−")


def _compact_title(raw_title: str) -> str:
    return raw_title.split(" (", 1)[0].strip()


def _last_accepted(run_obj: dict) -> dict | None:
    for step in reversed(run_obj.get("steps", [])):
        if step.get("accepted") and step.get("project") and step.get("result"):
            return step
    return None


def _extract_blind_triplet(house: dict) -> dict[_Goal, tuple[dict, dict]] | None:
    by_goal = {j.get("goal"): j for j in house.get("jobs", [])}
    out: dict[_Goal, tuple[dict, dict]] = {}
    geoms: set[str] = set()
    for goal in GOAL_ORDER:
        job = by_goal.get(goal.value)
        if not job:
            return None
        run_obj = job.get("runs", {}).get("blind")
        if not isinstance(run_obj, dict) or float(run_obj.get("score", 0.0)) <= EPS:
            return None
        step = _last_accepted(run_obj)
        if step is None:
            return None
        fixed = step["project"].get("input", {}).get("fixed")
        if not isinstance(fixed, list):
            return None
        geoms.add(json.dumps(fixed, sort_keys=True))
        out[goal] = (job, step)
    if len(geoms) != 3:
        return None
    return out


def _select_house(houses: list[dict]) -> tuple[dict, dict[_Goal, tuple[dict, dict]], int]:
    first_match: tuple[dict, dict[_Goal, tuple[dict, dict]]] | None = None
    success_count = 0
    for house in houses:
        triplet = _extract_blind_triplet(house)
        if triplet is None:
            continue
        success_count += 1
        if first_match is None:
            first_match = (house, triplet)
    if first_match is None:
        raise ValueError("Не найден дом с тремя разными положительными решениями blind")
    return first_match[0], first_match[1], success_count


def _find_changed_window(
    base_input: dict,
    next_input: dict,
    *,
    prefer_garden: bool,
) -> tuple[dict, dict, str]:
    base_fixed = base_input.get("fixed", [])
    next_fixed = next_input.get("fixed", [])
    roles = base_input.get("roles", [])
    modes = (True, False) if prefer_garden else (False,)
    for garden_only in modes:
        for w_idx, (b_row, n_row) in enumerate(zip(base_fixed, next_fixed, strict=False)):
            role = str(roles[w_idx]) if w_idx < len(roles) else ""
            if garden_only and role != _WallRole.GARDEN.value:
                continue
            for b_op, n_op in zip(b_row, n_row, strict=False):
                if b_op.get("kind") != _OpeningKind.WINDOW.value:
                    continue
                changed = any(
                    abs(float(n_op[k]) - float(b_op[k])) > EPS for k in ("width", "u", "b", "t")
                )
                if changed:
                    return b_op, n_op, role
    raise ValueError("Не найдено изменённое окно для иллюстрации")


def _describe_delta(b_op: dict, n_op: dict) -> tuple[str, float, float, float]:
    dw = round((float(n_op["width"]) - float(b_op["width"])) * 100)
    du = round((float(n_op["u"]) - float(b_op["u"])) * 100)
    db = round((float(n_op["b"]) - float(b_op["b"])) * 100)
    parts: list[str] = []
    if dw != 0:
        sign = "+" if dw > 0 else "−"
        parts.append(f"{sign}{abs(dw)} см ширины")
    if du != 0:
        side = "влево" if du < 0 else "вправо"
        parts.append(f"Сдвиг на {abs(du)} см {side}")
    if db != 0:
        direction = "ниже" if db < 0 else "выше"
        parts.append(f"Подоконник {direction} на {abs(db)} см")
    label = " · ".join(parts) if parts else "без изменений"
    return label, float(dw), float(du), float(db)


def _render_arrow(
    marker_id: str,
    color: str,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
) -> str:
    return (
        f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
        f'stroke="{color}" stroke-width="2.4" marker-end="url(#{marker_id})"/>'
    )


def _render_window_svg(
    goal: _Goal,
    level: float,
    b_op: dict,
    n_op: dict,
    role: str,
) -> str:
    accent = GOAL_ACCENTS[goal]
    tint = GOAL_TINTS[goal]
    marker_id = f"arr-{goal.value}"
    delta_label, dw, du, db = _describe_delta(b_op, n_op)

    bw, bb, bt = float(b_op["width"]), float(b_op["b"]), float(b_op["t"])
    nw, nb, nt = float(n_op["width"]), float(n_op["b"]), float(n_op["t"])
    bu, nu = float(b_op["u"]), float(n_op["u"])
    floor_base = int((bb + EPS) // level) * level
    b_sill, n_sill = (bb - floor_base) * 100.0, (nb - floor_base) * 100.0
    max_top = max(bt - floor_base, nt - floor_base, 1.0)
    scale = min(56.0, 126.0 / max_top)
    shift_px = (nu - bu) * scale

    cx, fy = 180.0, 214.0
    bx, by = cx - bw * scale / 2, fy - (bt - floor_base) * scale
    nx, ny = cx + shift_px - nw * scale / 2, fy - (nt - floor_base) * scale
    bw_px, bh_px = bw * scale, (bt - bb) * scale
    nw_px, nh_px = nw * scale, (nt - nb) * scale

    arrows: list[str] = []
    if dw > 0:
        ay = ny + nh_px / 2
        arrows.append(_render_arrow(marker_id, accent, bx + bw_px - 6, ay, nx + nw_px + 22, ay))
        arrows.append(_render_arrow(marker_id, accent, bx + 6, ay, nx - 22, ay))
    elif dw < 0:
        ay = ny + nh_px / 2
        arrows.append(_render_arrow(marker_id, accent, bx + bw_px + 18, ay, nx + nw_px - 6, ay))
        arrows.append(_render_arrow(marker_id, accent, bx - 18, ay, nx + 6, ay))
    if du != 0:
        ay = by + bh_px / 2
        x_end = cx + shift_px + (-28 if du < 0 else 28)
        arrows.append(_render_arrow(marker_id, accent, cx, ay, x_end, ay))
    if db != 0:
        ax = max(bx + bw_px, nx + nw_px) + 18
        if db < 0:
            y_bot = ny + nh_px
            y_top = y_bot - 24.0
            arrows.append(_render_arrow(marker_id, accent, ax, y_top, ax, y_bot))
        else:
            y_top = ny + nh_px
            y_bot = y_top + 24.0
            arrows.append(_render_arrow(marker_id, accent, ax, y_bot, ax, y_top))

    side_text = "стена в сад" if role == _WallRole.GARDEN.value else "фасад"
    if du != 0 and dw == 0 and db == 0:
        top_row = (
            '<text x="180" y="23" text-anchor="middle" font-size="11.5" fill="#4f676d">'
            f'Центр окна u · {_fmt(bu, 3)} → {_fmt(nu, 3)} м</text>'
        )
    else:
        top_left = f"До {_fmt(bw * 100, 0)} см, низ {_fmt(b_sill, 0)} см"
        top_right = f"После {_fmt(nw * 100, 0)} см, низ {_fmt(n_sill, 0)} см"
        top_row = (
            f'<text x="16" y="23" font-size="11.5" fill="#4f676d">{top_left}</text>'
            f'<text x="344" y="23" text-anchor="end" font-size="11.5" font-weight="bold"'
            f' fill="{accent}">{top_right}</text>'
        )
    return (
        '<svg viewBox="0 0 360 250" width="100%" height="250" role="img"'
        f' aria-label="{html.escape(delta_label)}">'
        '<defs>'
        f'<marker id="{marker_id}" viewBox="0 0 10 10" refX="7" refY="5"'
        ' markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
        f'<path d="M 0 0 L 10 5 L 0 10 z" fill="{accent}"/>'
        '</marker></defs>'
        '<rect x="0" y="0" width="360" height="250" rx="8" fill="#eef4f3"/>'
        f'{top_row}'
        f'<text x="180" y="47" text-anchor="middle" font-size="13.5" font-weight="bold"'
        f' fill="{accent}">{html.escape(delta_label)}</text>'
        '<line x1="16" y1="58" x2="344" y2="58" stroke="#d5e1df" stroke-width="1"/>'
        f'<line x1="26" y1="{fy:.1f}" x2="334" y2="{fy:.1f}"'
        ' stroke="#758d93" stroke-width="2"/>'
        f'<rect x="{nx:.1f}" y="{ny:.1f}" width="{nw_px:.1f}" height="{nh_px:.1f}"'
        f' fill="{tint}" stroke="{accent}" stroke-width="2.6" rx="2"/>'
        f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw_px:.1f}" height="{bh_px:.1f}"'
        ' fill="none" stroke="#6f858b" stroke-width="1.8" stroke-dasharray="5 4"/>'
        f'{"".join(arrows)}'
        f'<text x="26" y="235" font-size="11" fill="#4d656b">'
        f'Пол · {side_text} · пунктир — база</text>'
        '</svg>'
    )


def _metric_text(goal: _Goal, base_res: dict, next_res: dict) -> tuple[str, str]:
    if goal is _Goal.LIGHT:
        b, n = float(base_res["living"]), float(next_res["living"])
        pct = 100.0 * (n - b) / b if b > 0 else 0.0
        return f"{_fmt(b, 1)} → {_fmt(n, 1)} лк", f"прирост +{_fmt(pct, 1)}%"
    if goal is _Goal.PRIVACY:
        b, n = float(base_res["privateRays"]), float(next_res["privateRays"])
        pct = 100.0 * (b - n) / b if b > 0 else 0.0
        return (
            f"{int(round(b))} → {int(round(n))} луча",
            f"лучей с улицы на {_fmt(pct, 1)}% меньше",
        )
    b, n = float(base_res["garden"]), float(next_res["garden"])
    pct = 100.0 * (n - b) / b if b > 0 else 0.0
    return f"{_fmt(b, 2)} → {_fmt(n, 2)} м²", f"прирост площади +{_fmt(pct, 1)}%"


def _render_card(
    house_id: str,
    goal: _Goal,
    base_input: dict,
    base_res: dict,
    job: dict,
    step: dict,
) -> str:
    accent = GOAL_ACCENTS[goal]
    next_input = step["project"]["input"]
    b_op, n_op, role = _find_changed_window(
        base_input,
        next_input,
        prefer_garden=(goal is _Goal.GARDEN),
    )
    level = float(base_input.get("level", 3.0))
    svg = _render_window_svg(goal, level, b_op, n_op, role)
    main_val, sub_val = _metric_text(goal, base_res, step["result"])
    url = f"{DEEP_LINK_BASE}#{html.escape(house_id)}/{goal.value}/blind/3"
    return (
        '<article class="card">'
        f'<a class="card-title" style="color:{accent}" href="{url}">'
        f'{html.escape(GOAL_TITLES[goal])} ↗</a>'
        f'<p class="quote">«{html.escape(str(job["text"]))}»</p>'
        f'<div class="svg-wrap">{svg}</div>'
        '<div class="metric-box">'
        f'<div class="metric-vals">{main_val}</div>'
        f'<div class="metric-sub">{sub_val}</div>'
        '</div>'
        '</article>'
    )


def _render_html(
    house: dict,
    triplet: dict[_Goal, tuple[dict, dict]],
    success_count: int,
    total_houses: int,
) -> str:
    house_id = str(house["id"])
    title = html.escape(_compact_title(str(house.get("title", house_id))))
    base_input = house["base"]["project"]["input"]
    base_res = house["base"]["result"]
    cards = "".join(
        _render_card(house_id, g, base_input, base_res, triplet[g][0], triplet[g][1])
        for g in GOAL_ORDER
    )
    return f"""<!doctype html>
<html lang="ru">
<meta charset="utf-8">
<title>GenFacade · GF7 · {title}</title>
<style>
{STYLE}
</style>
<main>
  <header>
    <span>GenFacade &nbsp;/&nbsp; 3.7 &nbsp;+&nbsp; Qwen3-4B (без INT8)</span>
    <span>Пример &nbsp;·&nbsp; {title}</span>
  </header>
  <h1>Один дом и три просьбы заказчиков</h1>
  <p class="lead">Qwen без INT8 один раз выбирает цель по тексту, а GenFacade 3.7 проверяет
    до 3 вариантов окон, сохраняя план и участок.</p>
  <section class="cards">{cards}</section>
  <footer>
    <span>Это три отдельных проекта на одном синтетическом доме (дополнительный опыт).
      Три разных улучшения получены на <b>{success_count} из {total_houses}</b> домов.</span>
    <span>Лучи — расчёт видимости с улицы · сад — площадь оконных проёмов</span>
  </footer>
</main>
</html>
"""


def build_example(data_path: Path = DEFAULT_DATA, out_path: Path = DEFAULT_OUT) -> Path:
    if not data_path.is_file():
        raise FileNotFoundError(f"Missing required file: {data_path}")
    data = json.loads(data_path.read_text(encoding="utf-8"))
    houses = data.get("houses")
    if not isinstance(houses, list) or not houses:
        raise ValueError(f"Invalid houses list in {data_path}")
    house, triplet, success_count = _select_house(houses)
    content = _render_html(house, triplet, success_count, len(houses))
    _write_atomic(out_path, content)
    return out_path


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="GF7 16:9 single-slide example generator")
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)
    out = build_example(args.data, args.out)
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
