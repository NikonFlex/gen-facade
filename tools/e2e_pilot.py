#!/usr/bin/env python3
"""Сквозной мини-эксперимент Шаг 1 → Шаг 2 → Шаг 4 → Шаг 6 на независимых входах (gf#732).

    python3 tools/e2e_pilot.py --out outputs/e2e-pilot-cpu [--mode with_openings] [--limit 0]
    python3 tools/e2e_pilot.py --selftest

Прогоняет пары «SVG-план GenPlan + свободный русский текст» (`tools/e2e_pilot_cases.toml`)
через полный конвейер `genfacade.pipeline.generate` и оценивает каждый лист в `FacadeBench 0.2.1`.
На GPU (`home-3060`) с заданным `GENFACADE_STEP1_ADAPTER` и `layout/model.pt` работают реальные
модели Шага 1 (`Qwen3-4B` QLoRA) и Шага 4 (`GPT-10.8M + Страж`); на CPU без весов — честный стаб.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
import tomllib
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import facadebench  # noqa: E402
from facadebench.core import Status  # noqa: E402
from genfacade import baselines, config, pipeline  # noqa: E402
from genfacade.config import Config  # noqa: E402
from genfacade.models.stub import ModelError  # noqa: E402
from genfacade.plan.genplan_svg import PlanError  # noqa: E402
from genfacade.render.svg import sheet_svg  # noqa: E402
from genfacade.schema import Mode, PaletteRole  # noqa: E402
from tools import script_common  # noqa: E402

DEFAULT_MANIFEST = REPO_ROOT / "tools" / "e2e_pilot_cases.toml"


@dataclass(frozen=True)
class PilotCase:
    """Независимый входной кейс: SVG-план + свободный русский текст."""

    case_id: str
    plan: str
    footprint: str
    prompt: str


def load_cases(manifest: Path = DEFAULT_MANIFEST) -> list[PilotCase]:
    """Загрузить список независимых кейсов из TOML-манифеста."""
    raw = tomllib.loads(manifest.read_text(encoding="utf-8"))
    return [
        PilotCase(
            case_id=str(item["id"]),
            plan=str(item["plan"]),
            footprint=str(item.get("footprint", "")),
            prompt=str(item["prompt"]),
        )
        for item in raw["cases"]
    ]


def _bench_counts(sheet_path: Path, mode: Mode) -> dict[str, object]:
    task = facadebench.task_from_sheet(sheet_path, mode=mode.value)
    rep = facadebench.evaluate(sheet_path, task=task)
    hard_fail = [
        c.id for c in rep.definitions if c.hard and rep.checks[c.id].status is Status.FAIL
    ]
    soft_fail = [
        c.id for c in rep.definitions if not c.hard and rep.checks[c.id].status is Status.FAIL
    ]
    unknown = sum(1 for out in rep.checks.values() if out.status is Status.UNKNOWN)
    return {
        "facadebench_profile": rep.profile,
        "facadebench_status": rep.status.value,
        "hard_failed": hard_fail,
        "soft_failed": soft_fail,
        "info_unknown": unknown,
    }


def _main_material(spec: dict[str, object]) -> str:
    materials = spec.get("materials")
    if isinstance(materials, list):
        for item in materials:
            if isinstance(item, dict) and item.get("role") == PaletteRole.MAIN.value:
                return str(item.get("kind", ""))
    return ""


def _collect_success(
    case: PilotCase,
    case_dir: Path,
    mode: Mode,
    elapsed: float,
) -> dict[str, object]:
    meta = json.loads((case_dir / pipeline.META).read_text(encoding="utf-8"))
    sheet = json.loads((case_dir / pipeline.SHEET_JSON).read_text(encoding="utf-8"))
    spec = sheet["spec"]
    plan = json.loads((case_dir / pipeline.PLAN_JSON).read_text(encoding="utf-8"))
    sides = plan["sides"]
    layout_trace = meta.get("layout") or {}
    bench = _bench_counts(case_dir / pipeline.SHEET_JSON, mode)
    return {
        "case_id": case.case_id,
        "plan": case.plan,
        "footprint": case.footprint,
        "prompt": case.prompt,
        "ok": True,
        "refusal": None,
        "step1_model": meta.get("step1_model", "stub"),
        "step1_fallback": bool(meta.get("step1_fallback", False)),
        "step4_model": layout_trace.get("model", "stub"),
        "attempts": len(layout_trace.get("attempts") or []),
        "floors": int(spec["floors"]),
        "roof_kind": str(spec["roof"]["kind"]),
        "style": str(spec.get("style", "")),
        "main_material": _main_material(spec),
        "sides_count": len(sides),
        "plan_openings_count": sum(len(s.get("openings", [])) for s in sides),
        "validator_errors": int(meta.get("errors", 0)),
        "validator_warnings": int(meta.get("warnings", 0)),
        "elapsed_s": round(elapsed, 2),
        **bench,
    }


def _run_cpu_fallback(req: pipeline.PlanRun, svg: str, out: Path, cfg: Config) -> None:
    """Прогон на CPU без `layout/model.pt`: Шаги 1–3, правило GenPlan на Шаге 4, Шаги 5–6."""
    out.mkdir(parents=True, exist_ok=True)
    (out / pipeline.INPUT_PLAN).write_text(svg, encoding="utf-8")
    (out / pipeline.REQUEST).write_text(req.model_dump_json(indent=2), encoding="utf-8")
    done: list[int] = []
    bare, response = pipeline._prepare(req, svg, out, cfg, done)
    fallback = response is not None and response.fallback
    raw = baselines.genplan(bare, cfg)
    checked = pipeline._check(raw, cfg, {"model": "genplan-rule-cpu", "attempts": []})
    raw_svg = sheet_svg(checked.raw, cfg, violations=[], annotations=False)
    snap_svg = sheet_svg(checked.sheet, cfg, violations=checked.violations, annotations=False)
    pipeline._write(out, 4, checked.raw, raw_svg)
    pipeline._write(out, 5, checked.sheet, snap_svg)
    base = {
        "source": req.plan,
        "input": pipeline.REQUEST,
        "plan_input": pipeline.INPUT_PLAN,
        "request": req.model_dump(),
        "step1_model": "qlora-v3" if response and not fallback else "stub",
        "step1_fallback": fallback,
        "steps": pipeline._steps([*done, 4, 5, 6]),
        "layout": checked.layout,
        **pipeline._validation(out, checked.violations),
    }
    pipeline.finish(checked.sheet, out, cfg, base)


def _run_one(case: PilotCase, out_dir: Path, cfg: Config, mode: Mode) -> dict[str, object]:
    case_dir = out_dir / case.case_id
    plan_path = REPO_ROOT / case.plan
    svg_text = plan_path.read_text(encoding="utf-8")
    req = pipeline.PlanRun(plan=plan_path.name, text=case.prompt, mode=mode)
    t0 = time.perf_counter()
    try:
        if pipeline.trained_model(cfg.models.layout) is not None:
            pipeline.generate(req, svg_text, case_dir, cfg)
        else:
            _run_cpu_fallback(req, svg_text, case_dir, cfg)
    except (PlanError, ModelError) as exc:
        return {
            "case_id": case.case_id,
            "plan": case.plan,
            "footprint": case.footprint,
            "prompt": case.prompt,
            "ok": False,
            "refusal": exc.record(),
            "elapsed_s": round(time.perf_counter() - t0, 2),
            "facadebench_status": "REFUSAL",
            "hard_failed": [],
            "soft_failed": [],
        }
    return _collect_success(case, case_dir, mode, time.perf_counter() - t0)


def run_pilot(
    cases: Sequence[PilotCase],
    out_dir: Path,
    *,
    mode: Mode = Mode.WITH_OPENINGS,
    cfg: Config | None = None,
) -> dict[str, object]:
    """Прогнать все кейсы сквозь конвейер и сохранить `summary.json` + `report.md`."""
    active_cfg = config.load() if cfg is None else cfg
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = [_run_one(case, out_dir, active_cfg, mode) for case in cases]
    succeeded = sum(1 for r in rows if r["ok"])
    fb_pass = sum(1 for r in rows if r["facadebench_status"] == Status.PASS.value)
    summary = {
        "mode": mode.value,
        "total": len(rows),
        "succeeded": succeeded,
        "refused": len(rows) - succeeded,
        "facadebench_pass": fb_pass,
        "step1_models": sorted({str(r.get("step1_model", "stub")) for r in rows if r["ok"]}),
        "step4_models": sorted({str(r.get("step4_model", "stub")) for r in rows if r["ok"]}),
        "rows": rows,
    }
    (out_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (out_dir / "report.md").write_text(render_markdown(summary), encoding="utf-8")
    return summary


def render_markdown(summary: dict[str, object]) -> str:
    """Сформировать Markdown-таблицу результатов сквозного пилота."""
    raw_rows = summary["rows"]
    rows = raw_rows if isinstance(raw_rows, list) else []
    s1 = summary["step1_models"]
    s4 = summary["step4_models"]
    step1_label = ", ".join(str(x) for x in (s1 if isinstance(s1, list) else []))
    step4_label = ", ".join(str(x) for x in (s4 if isinstance(s4, list) else []))
    lines = [
        f"- Режим: `{summary['mode']}`",
        f"- Успешных прогонов: **{summary['succeeded']}/{summary['total']}** "
        f"(отказов: {summary['refused']})",
        f"- `FacadeBench 0.2.1` PASS: **{summary['facadebench_pass']}/{summary['total']}**",
        f"- Шаг 1: `{step1_label}` · Шаг 4: `{step4_label}`",
        "",
        "| Кейс | План | Контур | Сторон / проёмов | Этажи / крыша / стиль | "
        "Валидатор (err/warn) | FacadeBench 0.2.1 | Время, с |",
        "|---|---|---|---:|---|---|---|---:|",
    ]
    for r in rows:
        plan_name = Path(str(r["plan"])).name
        if not r["ok"]:
            lines.append(
                f"| `{r['case_id']}` | `{plan_name}` | {r['footprint']} | — | — | — | "
                f"REFUSAL | {r['elapsed_s']:.2f} |"
            )
            continue
        fb_note = str(r["facadebench_status"])
        if r["hard_failed"]:
            fb_note += f" ({', '.join(r['hard_failed'])})"
        elif r["soft_failed"]:
            fb_note += f" [soft: {', '.join(r['soft_failed'])}]"
        lines.append(
            f"| `{r['case_id']}` | `{plan_name}` | {r['footprint']} | "
            f"{r['sides_count']} / {r['plan_openings_count']} | "
            f"{r['floors']}F / `{r['roof_kind']}` / `{r['style'] or '—'}` | "
            f"{r['validator_errors']} / {r['validator_warnings']} | "
            f"{fb_note} | {r['elapsed_s']:.2f} |"
        )
    return "\n".join(lines) + "\n"


def selftest() -> int:
    """Быстрая самопроверка манифеста и прогона на 1 кейсе."""
    bad: list[str] = []
    cases = load_cases()
    if not (15 <= len(cases) <= 20):
        bad.append(f"ожидалось 15–20 кейсов, в манифесте {len(cases)}")
    with tempfile.TemporaryDirectory(prefix="e2e-pilot-selftest-") as td:
        summary = run_pilot(cases[:1], Path(td), mode=Mode.WITH_OPENINGS)
        if summary["succeeded"] != 1:
            bad.append("первый кейс не прошёл сквозной прогон")
        if not asdict(cases[0])["case_id"]:
            bad.append("пустой case_id")
    return script_common.report(
        bad, f"e2e_pilot проверен (манифест={len(cases)} кейсов, 1 прогон ok)"
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selftest", action="store_true", help="запустить самопроверку")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--out", type=Path, default=Path("outputs/e2e-pilot"))
    parser.add_argument("--mode", choices=[m.value for m in Mode], default=Mode.WITH_OPENINGS.value)
    parser.add_argument("--config", type=Path, default=None, help="папка переопределения конфига")
    parser.add_argument("--limit", type=int, default=0, help="ограничить число кейсов (0 — все)")
    return parser


def main(argv: list[str] | None = None) -> int:
    opts = _build_parser().parse_args(argv)
    if opts.selftest:
        return selftest()
    cases = load_cases(opts.manifest)
    if opts.limit > 0:
        cases = cases[:opts.limit]
    cfg = config.load(opts.config) if opts.config else config.load()
    summary = run_pilot(cases, opts.out, mode=Mode(opts.mode), cfg=cfg)
    print(render_markdown(summary))
    return 0 if summary["succeeded"] == summary["total"] else 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
