"""Одностраничная русская A4-сводка исследования GF7 (без JS и внешних зависимостей)."""

from __future__ import annotations

import argparse
import html
import json
import os
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

BASE_URL = "https://nikusya-vps--8867.getbb.app/"
TRANSFER_URL = f"{BASE_URL}transfer/"

DEFAULT_RESULTS = Path("outputs/gf7/results.json")
DEFAULT_DATA = Path("outputs/gf7/web/data.json")
DEFAULT_TRANSFER_RESULTS = Path("outputs/gf7/transfer/results.json")
DEFAULT_TRANSFER_DATA = Path("outputs/gf7/web/transfer/data.json")
DEFAULT_OUT = Path("outputs/gf7/web/brief.html")

MAIN_METHODS = ("agent", "blind", "keyword", "fixed", "oracle")
TRANSFER_METHODS = ("blind", "keyword", "fixed", "oracle")
METHOD_NAMES = {
    "agent": "Qwen",
    "blind": "Qwen без перепланирования",
    "keyword": "Словарь",
    "fixed": "Алгоритм без текста",
    "oracle": "Заданная цель",
}
GOAL_LABELS = {"light": "Свет", "privacy": "Обзор", "garden": "Сад"}


class _OpeningKind(Enum):
    WINDOW = "window"


class _WallRole(Enum):
    GARDEN = "garden"


STYLE = """
@page { size: A4 portrait; margin: 0; }
* { box-sizing: border-box; }
body {
  margin: 0; background: #e7eeed; color: #142d34;
  font: 12px/1.38 "DejaVu Sans", sans-serif;
}
main {
  margin: auto; width: 794px; padding: 24px 34px 18px;
  background: #fff; min-height: 1120px; max-height: 1122px; display: flex; flex-direction: column;
}
header, footer { display: flex; align-items: center; justify-content: space-between; gap: 16px; }
header, footer, h2 {
  font-size: 9.8px; font-weight: bold; text-transform: uppercase;
  letter-spacing: 0.9px; color: #0c695f;
}
header { border-top: 5px solid #0a6b60; padding-top: 10px; }
h1 { font-size: 25px; letter-spacing: -0.6px; margin: 12px 0 5px; line-height: 1.16; }
h2 { margin: 0 0 6px; }
p { margin: 0; }
b { color: #104e48; }
.lead { font-size: 13px; line-height: 1.4; }
section { margin-top: 13px; }
.kpis { display: grid; grid-template-columns: repeat(4, 1fr); gap: 9px; margin-top: 12px; }
.kpi { background: #eff4f4; border-radius: 6px; padding: 9px 10px; }
.kpi .val {
  font-size: 17.5px; font-weight: bold; color: #086558;
  display: block; margin-bottom: 2px;
}
.kpi .lbl { font-size: 9.5px; color: #4b6067; line-height: 1.3; }
table {
  border-collapse: collapse; width: 100%;
  font-size: 11.2px; font-variant-numeric: tabular-nums;
}
th, td { padding: 5px 6px; text-align: right; border-bottom: 1px solid #dfe6e4; }
th { font-size: 9.5px; color: #49646a; }
th:first-child, td:first-child { text-align: left; }
.nowrap { white-space: nowrap; }
.agent, .blind { background: #e5f4ee; color: #086558; font-weight: bold; }
.all9 { background: #f6f8f8; color: #4b6067; font-style: italic; }
.barcell { white-space: nowrap; }
.bar {
  display: inline-block; width: 62px; height: 8px; background: #e6eded;
  margin-right: 6px; vertical-align: middle; border-radius: 2px; overflow: hidden;
}
.bar i { display: block; height: 8px; background: #8fa3a8; }
.agent .bar i, .blind .bar i { background: #0a6b60; }
.keyword .bar i { background: #ba713b; }
.conclusion {
  border-left: 4px solid #c57d42; background: #fcf6ef;
  padding: 10px 13px; font-size: 11.2px; line-height: 1.44;
}
.grid2 { display: grid; grid-template-columns: 1.12fr 0.88fr; gap: 14px; align-items: stretch; }
.box {
  background: #f7fafa; border: 1px solid #dce6e4;
  border-radius: 6px; padding: 10px 12px; display: flex; flex-direction: column;
}
.small { color: #4b6067; font-size: 9.8px; line-height: 1.38; margin-top: 6px; }
.note-top { margin: 0 0 6px; }
.disclaimer { margin-top: 12px; }
a { color: #086459; text-decoration: none; font-weight: bold; }
footer {
  border-top: 1px solid #bccbc8; padding-top: 9px;
  margin-top: auto; font-size: 9.5px; white-space: nowrap;
}
@media print {
  main { width: 210mm; min-height: 296mm; max-height: 297mm; }
  body { background: #fff; }
}
""".strip()


@dataclass(frozen=True)
class BriefPaths:
    results: Path = DEFAULT_RESULTS
    data: Path = DEFAULT_DATA
    transfer_results: Path = DEFAULT_TRANSFER_RESULTS
    transfer_data: Path = DEFAULT_TRANSFER_DATA
    out: Path = DEFAULT_OUT


def _load_json(path: Path) -> dict:
    if not path.is_file():
        raise FileNotFoundError(f"Missing required file: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in {path}")
    return data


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


def _fmt(val: float, digits: int = 2) -> str:
    return f"{val:.{digits}f}".replace(".", ",").replace("-", "−")


def _fmt_ci(ci: dict) -> str:
    sign = "+" if ci["mean"] > 0 else ""
    return f"{sign}{_fmt(ci['mean'])} п.п. [{_fmt(ci['low'])} … {_fmt(ci['high'])}]"


def _hits(method_obj: dict, total: int) -> int:
    return round(float(method_obj.get("goal_accuracy", 0.0)) * total)


def _agent_score(job: dict) -> float:
    return float(job.get("runs", {}).get("agent", {}).get("score", 0.0))


def _compact_title(raw_title: str) -> str:
    return raw_title.split(" (", 1)[0].strip()


def _pick_demo_house(web_data: dict) -> dict | None:
    houses = web_data.get("houses", [])
    if not houses:
        return None
    best_house = houses[0]
    best_key = (-1, -1, -1.0)
    for house in houses:
        jobs = house.get("jobs", [])
        improved = sum(1 for j in jobs if _agent_score(j) > 1e-6)
        garden_ok = int(any(j.get("goal") == "garden" and _agent_score(j) > 1e-6 for j in jobs))
        total_score = sum(_agent_score(j) for j in jobs)
        key = (improved, garden_ok, total_score)
        if key > best_key:
            best_key = key
            best_house = house
    return best_house


def _first_changed_window(
    base_fixed: list,
    next_fixed: list,
    roles: list,
    *,
    garden_only: bool,
) -> tuple[dict, dict, str] | None:
    for w_idx, (b_row, n_row) in enumerate(zip(base_fixed, next_fixed, strict=False)):
        role = str(roles[w_idx]) if w_idx < len(roles) else ""
        if garden_only and role != _WallRole.GARDEN.value:
            continue
        for b_op, n_op in zip(b_row, n_row, strict=False):
            if b_op.get("kind") != _OpeningKind.WINDOW.value:
                continue
            dw = abs(float(n_op["width"]) - float(b_op["width"]))
            db = abs(float(n_op["b"]) - float(b_op["b"]))
            if dw > 1e-6 or db > 1e-6:
                return b_op, n_op, role
    return None


def _find_window_pair(house: dict) -> tuple[dict, dict, str, str] | None:
    base_input = house.get("base", {}).get("project", {}).get("input", {})
    base_fixed = base_input.get("fixed", [])
    roles = base_input.get("roles", [])
    jobs = sorted(house.get("jobs", []), key=lambda j: 0 if j.get("goal") == "garden" else 1)
    for garden_only in (True, False):
        for job in jobs:
            goal = str(job.get("goal", ""))
            steps = reversed(job.get("runs", {}).get("agent", {}).get("steps", []))
            for step in steps:
                proj = step.get("project") if step.get("accepted") else None
                if not proj:
                    continue
                next_fixed = proj.get("input", {}).get("fixed", [])
                found = _first_changed_window(
                    base_fixed, next_fixed, roles, garden_only=garden_only
                )
                if found:
                    return found[0], found[1], goal, found[2]
    for w_idx, b_row in enumerate(base_fixed):
        role = str(roles[w_idx]) if w_idx < len(roles) else ""
        for b_op in b_row:
            if b_op.get("kind") == _OpeningKind.WINDOW.value:
                return b_op, b_op, "garden", role
    return None


def _render_window_svg(house: dict) -> str:
    pair = _find_window_pair(house)
    if pair is None:
        return '<svg viewBox="0 0 280 156" width="100%" height="156" aria-label="Окно"></svg>'
    b_op, n_op, goal, role = pair
    level = float(house.get("base", {}).get("project", {}).get("input", {}).get("level", 3.0))
    bw, bb, bt = float(b_op["width"]), float(b_op["b"]), float(b_op["t"])
    nw, nb, nt = float(n_op["width"]), float(n_op["b"]), float(n_op["t"])
    floor_base = int((bb + 1e-6) // level) * level
    b_sill, n_sill = (bb - floor_base) * 100.0, (nb - floor_base) * 100.0
    max_top = max(bt - floor_base, nt - floor_base, 1.0)
    scale = min(36.0, 82.0 / max_top)
    cx, fy = 140.0, 134.0
    bx, by = cx - bw * scale / 2, fy - (bt - floor_base) * scale
    nx, ny = cx - nw * scale / 2, fy - (nt - floor_base) * scale
    bw_px, bh_px = bw * scale, (bt - bb) * scale
    nw_px, nh_px = nw * scale, (nt - nb) * scale
    g_label = html.escape(GOAL_LABELS.get(goal, goal))
    side_note = "стена в сад" if role == _WallRole.GARDEN.value else "окно"
    return (
        '<svg viewBox="0 0 280 156" width="100%" height="156" role="img"'
        ' aria-label="Окно до и после">'
        '<rect x="0" y="0" width="280" height="156" rx="6" fill="#f3f7f6"/>'
        f'<text x="12" y="19" font-size="9.5" fill="#4f676d">'
        f'До {_fmt(bw * 100, 0)} см, низ {_fmt(b_sill, 0)} см</text>'
        '<text x="268" y="19" text-anchor="end" font-size="9.5" font-weight="bold"'
        f' fill="#086558">После {_fmt(nw * 100, 0)} см, низ {_fmt(n_sill, 0)} см</text>'
        '<text x="12" y="34" font-size="8.5" fill="#637b80">'
        'Пунктир — база · заливка — принятая правка</text>'
        '<line x1="12" y1="42" x2="268" y2="42" stroke="#dce6e4" stroke-width="1"/>'
        f'<line x1="20" y1="{fy:.1f}" x2="260" y2="{fy:.1f}"'
        ' stroke="#7e9499" stroke-width="1.5"/>'
        f'<rect x="{nx:.1f}" y="{ny:.1f}" width="{nw_px:.1f}" height="{nh_px:.1f}"'
        ' fill="#d6efe7" stroke="#0a6b60" stroke-width="2" rx="2"/>'
        f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw_px:.1f}" height="{bh_px:.1f}"'
        ' fill="none" stroke="#809499" stroke-width="1.5" stroke-dasharray="4 3"/>'
        f'<text x="20" y="148" font-size="8.5" fill="#526b71">'
        f'Пол · {side_note} · цель {g_label}</text>'
        '</svg>'
    )


def _bar_cell(value: float, max_val: float, *, bold: bool = False) -> str:
    width = max(0.0, min(100.0, 100.0 * value / max_val))
    text = f"<b>{_fmt(value)}%</b>" if bold else f"{_fmt(value)}%"
    return (
        f'<td class="barcell">'
        f'<span class="bar"><i style="width:{width:.1f}%"></i></span>{text}</td>'
    )


def _render_main_rows(results: dict) -> str:
    methods = results["methods"]
    total = int(results["jobs_count"])
    all9 = results["all9"]
    max_mean = max(
        max(float(methods[m]["mean"]) for m in MAIN_METHODS),
        float(all9["mean"]),
        1.0,
    )
    rows: list[str] = []
    for mid in MAIN_METHODS:
        m = methods[mid]
        acc_str = f"{_hits(m, total)}/{total}" if "goal_accuracy" in m else "—"
        g = m["by_goal"]
        rows.append(
            f'<tr class="{mid}">'
            f'<td>{html.escape(METHOD_NAMES[mid])}</td>'
            f'<td>{acc_str}</td>'
            f'{_bar_cell(float(m["mean"]), max_mean, bold=True)}'
            f'<td class="nowrap">{m["improved"]} из {total}</td>'
            f'<td>{_fmt(g["light"]["mean"])}</td>'
            f'<td>{_fmt(g["privacy"]["mean"])}</td>'
            f'<td>{_fmt(g["garden"]["mean"])}</td>'
            f'</tr>'
        )
    bg = all9["by_goal"]
    rows.append(
        '<tr class="all9">'
        '<td>Полный перебор (9 проверок)</td><td>—</td>'
        f'{_bar_cell(float(all9["mean"]), max_mean)}'
        f'<td class="nowrap">{all9["improved"]} из {total}</td>'
        f'<td>{_fmt(bg["light"])}</td>'
        f'<td>{_fmt(bg["privacy"])}</td>'
        f'<td>{_fmt(bg["garden"])}</td>'
        '</tr>'
    )
    return "".join(rows)


def _render_transfer_rows(transfer_results: dict) -> str:
    methods = transfer_results["methods"]
    total = int(transfer_results["jobs_count"])
    n_houses = int(transfer_results["houses_count"])
    max_mean = max(max(float(methods[m]["mean"]) for m in TRANSFER_METHODS), 1.0)
    rows: list[str] = []
    for mid in TRANSFER_METHODS:
        m = methods[mid]
        rows.append(
            f'<tr class="{mid}">'
            f'<td>{html.escape(METHOD_NAMES[mid])}</td>'
            f'{_bar_cell(float(m["mean"]), max_mean, bold=True)}'
            f'<td class="nowrap">{m["improved"]} из {total}</td>'
            f'<td class="nowrap">{m["houses_three_useful"]} из {n_houses}</td>'
            f'</tr>'
        )
    return "".join(rows)


def _render_subgroups(method_obj: dict) -> str:
    sub = method_obj.get("by_subgroup")
    if not isinstance(sub, dict):
        return ""
    labels = (("direct", "прямые"), ("indirect", "косвенные"), ("distract", "с отвлечением"))
    parts = [f"{lbl} {sub[k]['correct']}/{sub[k]['count']}" for k, lbl in labels if k in sub]
    return " · ".join(parts)


def _verdict_text(paired_ci: dict) -> tuple[str, str]:
    ci_fix = paired_ci["agent_vs_fixed"]
    ci_kw = paired_ci["agent_vs_keyword"]
    ci_bl = paired_ci["agent_vs_blind"]
    qwen_win = float(ci_fix["low"]) > 0.0 and float(ci_kw["low"]) > 0.0
    if qwen_win:
        main = (
            "Выигрыш Qwen подтверждён. Нижняя граница обоих описательных интервалов "
            "против алгоритма без текста и словаря выше нуля."
        )
    else:
        main = (
            "Выигрыш Qwen не подтверждён. Для вывода нужна нижняя граница выше нуля "
            "сразу против алгоритма без текста и против словаря."
        )
    low, high = float(ci_bl["low"]), float(ci_bl["high"])
    if low > 0.0:
        replan = "Перепланирование помогло, интервал против версии без него выше нуля."
    elif high < 0.0:
        replan = "Перепланирование проиграло, интервал против версии без него ниже нуля."
    elif low == 0.0 and high == 0.0:
        replan = "Результаты с перепланированием и без него совпали."
    else:
        replan = "Польза перепланирования не подтверждена, интервал пересекает ноль."
    return main, replan


def _render_demo_metrics(house: dict) -> str:
    parts: list[str] = []
    for goal in ("light", "privacy", "garden"):
        job = next((j for j in house.get("jobs", []) if j.get("goal") == goal), None)
        score = _agent_score(job) if job else 0.0
        parts.append(f"<b>{GOAL_LABELS[goal]}</b> {_fmt(score)}%")
    return " &nbsp;·&nbsp; ".join(parts)


def _privacy_note(main_all9: dict, n_main: int) -> str:
    priv = float(main_all9["by_goal"]["privacy"])
    total_variants = n_main * 9
    if priv <= 1e-6:
        return (
            f"На {n_main} основных домах ({total_variants} проверок, по 9 на дом) "
            f"средний прирост обзора составил {_fmt(priv)}%."
        )
    return (
        f"На {n_main} основных домах ({total_variants} проверок, по 9 на дом) "
        f"средний потолок обзора составил {_fmt(priv)}%."
    )


def _render_html(
    results: dict,
    web_data: dict,
    transfer_results: dict,
    transfer_data: dict,
) -> str:
    total_main = int(results["jobs_count"])
    n_main = int(results["houses_count"])
    n_tr = int(transfer_results["houses_count"])
    agent = results["methods"]["agent"]
    kw = results["methods"]["keyword"]
    oracle = results["methods"]["oracle"]
    ci = results["paired_ci"]
    verdict_main, verdict_replan = _verdict_text(ci)

    demo_house = _pick_demo_house(web_data)
    demo_id = demo_house["id"] if demo_house else "h01"
    raw_title = demo_house.get("title", demo_id) if demo_house else demo_id
    demo_title = html.escape(_compact_title(raw_title))
    demo_svg = _render_window_svg(demo_house) if demo_house else ""
    demo_metrics = _render_demo_metrics(demo_house) if demo_house else ""

    first_tr = transfer_results.get("first_three_useful_blind")
    tr_houses = transfer_data.get("houses", [])
    tr_link_id = first_tr or (tr_houses[0]["id"] if tr_houses else "h13")
    if first_tr:
        tr_demo = f"Первый дом с тремя разными полезными решениями <b>{html.escape(first_tr)}</b>."
    else:
        tr_demo = "На переносе нет дома с тремя разными полезными решениями."

    tr_all9 = transfer_results["all9"]
    tr_reach = tr_all9["reachable_by_goal"]
    main_all9 = results["all9"]
    priv_note = _privacy_note(main_all9, n_main)

    return f"""<!doctype html>
<html lang="ru">
<meta charset="utf-8">
<title>GenFacade · GF7 · Один дом для трёх заказчиков</title>
<style>
{STYLE}
</style>
<main>
  <header>
    <span>GenFacade &nbsp;/&nbsp; 3.7 &nbsp;+&nbsp; Qwen3-4B · INT8</span>
    <span>GF7 · Первичный опыт &nbsp;·&nbsp; 22 декабря 2026</span>
  </header>
  <h1>Один дом для трёх заказчиков</h1>
  <p class="lead">Сравниваем выбор стратегии по русским просьбам о <b>свете</b>,
    <b>приватности</b> и <b>панораме сада</b> (три проверки на задание, строгая проверка дома).</p>

  <div class="kpis">
    <div class="kpi"><span class="val">{_hits(agent, total_main)} из {total_main}</span>
      <span class="lbl">Верно определено целей · Qwen ({_render_subgroups(agent)})</span></div>
    <div class="kpi"><span class="val">{_hits(kw, total_main)} из {total_main}</span>
      <span class="lbl">Верно определено целей · Словарь ({_render_subgroups(kw)})</span></div>
    <div class="kpi"><span class="val">{agent["houses_three_useful"]} из {n_main}</span>
      <span class="lbl">Домов с тремя разными улучшениями
        (заданная цель {oracle["houses_three_useful"]})</span></div>
    <div class="kpi"><span class="val">{_fmt(main_all9["by_goal"]["privacy"])}%</span>
      <span class="lbl">Обзор при 9 проверках ({n_main} домов)</span></div>
  </div>

  <section>
    <h2>Основная выборка · {n_main} домов × 3 просьбы = {total_main} прогонов</h2>
    <table>
      <tr><th>Метод</th><th>Цель</th><th>Средний балл</th><th>Улучшено</th>
        <th>Свет</th><th>Обзор</th><th>Сад</th></tr>
      {_render_main_rows(results)}
    </table>
    <p class="small">Балл — % улучшения относительно базы по настоящей цели (до 100%,
      отрицательные сохраняются). Обзор — сокращение числа лучей с улицы в спальни;
      сад — площадь окон гостиных в сад (приближение для панорамы).
      Переключений второго шага у Qwen {agent["switches"]}, отказов {agent["refusals"]}.</p>
  </section>

  <section class="conclusion">
    <b>Парные разности на дом и 95% описательные интервалы (10 000 выборок, п.п.)</b><br>
    Против алгоритма без текста {_fmt_ci(ci["agent_vs_fixed"])} &nbsp;·&nbsp;
    Против словаря {_fmt_ci(ci["agent_vs_keyword"])} &nbsp;·&nbsp;
    Против версии без перепланирования {_fmt_ci(ci["agent_vs_blind"])}<br>
    <b>Вывод.</b> {html.escape(verdict_main)} {html.escape(verdict_replan)}
  </section>

  <section class="grid2">
    <div class="box">
      <h2>Перенос · {n_tr} домов (h13…h48)</h2>
      <p class="small note-top">Те же 12 троек просьб повторены трижды на других домах,
        один выбор цели без перепланирования. В основное сравнение не входит.</p>
      <table>
        <tr><th>Метод</th><th>Средний балл</th><th>Улучшено</th><th>3 решения</th></tr>
        {_render_transfer_rows(transfer_results)}
      </table>
      <p class="small">При 9 проверках три разные полезные геометрии достижимы на
        <b>{tr_all9["houses_three_distinct_reachable"]} из {n_tr}</b>
        (свет {tr_reach["light"]}, обзор {tr_reach["privacy"]},
        сад {tr_reach["garden"]}). {tr_demo}</p>
    </div>
    <div class="box">
      <h2>Пример · {demo_title}</h2>
      {demo_svg}
      <p class="small nowrap">{demo_metrics}</p>
      <p class="small">
        <a href="{BASE_URL}#{html.escape(demo_id)}/garden/agent/3">
          Открыть {html.escape(demo_id)} в галерее ↗</a>
      </p>
    </div>
  </section>

  <p class="small disclaimer">Синтетические дома и формулировки. Эстетика, теплопотери и реальные
    здания не оценивались. {priv_note}</p>
  <footer>
    <span>ИТМО · gf#782</span>
    <span>
      <a href="{BASE_URL}">Галерея 12 ↗</a> &nbsp;·&nbsp;
      <a href="{TRANSFER_URL}">Перенос 36 ↗</a> &nbsp;·&nbsp;
      <a href="{TRANSFER_URL}#{html.escape(tr_link_id)}/garden/blind/3">
        {html.escape(tr_link_id)} ↗</a>
    </span>
  </footer>
</main>
</html>
"""


def build_brief(paths: BriefPaths | None = None) -> Path:
    cfg = paths if paths is not None else BriefPaths()
    results = _load_json(cfg.results)
    web_data = _load_json(cfg.data)
    transfer_results = _load_json(cfg.transfer_results)
    transfer_data = _load_json(cfg.transfer_data)
    content = _render_html(results, web_data, transfer_results, transfer_data)
    _write_atomic(cfg.out, content)
    return cfg.out


def _parse_args(argv: list[str] | None = None) -> BriefPaths:
    parser = argparse.ArgumentParser(description="GF7 single-page A4 brief generator")
    parser.add_argument("--results", type=Path, default=DEFAULT_RESULTS)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--transfer-results", type=Path, default=DEFAULT_TRANSFER_RESULTS)
    parser.add_argument("--transfer-data", type=Path, default=DEFAULT_TRANSFER_DATA)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ns = parser.parse_args(argv)
    return BriefPaths(
        results=ns.results,
        data=ns.data,
        transfer_results=ns.transfer_results,
        transfer_data=ns.transfer_data,
        out=ns.out,
    )


def main(argv: list[str] | None = None) -> None:
    out = build_brief(_parse_args(argv))
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
