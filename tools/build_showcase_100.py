"""Сборка демонстрационного набора из ровно 100 максимально разнообразных домов (gf#774).

Набор охватывает:
- все 12 архитектурных стилей (`styles.toml`) и их цветовые палитры;
- 35 форм планов (15 встроенных пресетов + 20 процедурных причудливых контуров: Z, H, F,
  вертушка, каскад, двойной эркер, асимметричный П-двор, двойной ризалит, крест, башня и др.);
- 6 видов крыш (`gable`, `hip`, `mansard`, `flat`, `shed`, `half_hip`);
- этажность 1, 2 и 3 этажа (плюс одноэтажные крылья и мансарды);
- все 7 типов переплётов окон, 9 видов дверей, ставни, наличники, козырьки, декор и оба режима
  генерации (`with_openings` и `blind`).

Примеры запуска:
  python3 -m tools.build_showcase_100 --dry-run
  python3 -m tools.build_showcase_100 --stub --only sc-001,sc-050 --out-dir /tmp/sc-check
  python3 -m tools.build_showcase_100 --config cfg --shard-index 0 --shard-count 2
  python3 -m tools.build_showcase_100 --merge-dirs shard0 shard1 --out-dir outputs/showcase100
"""

from __future__ import annotations

import argparse
import html
import json
import os
import shutil
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from genfacade import config, pipeline
from genfacade.models.step1_lora import ADAPTER_ENV_VAR
from genfacade.models.stub import ModelError
from genfacade.schema import OPENINGS, LlmProvider, Mode, RoofKind, Severity
from tools.showcase_plans import PROCEDURAL_BY_NAME, PROCEDURAL_PLANS, render_plan_svg

ROOT = Path(__file__).resolve().parent.parent
PRESETS = ROOT / "tests" / "fixtures" / "presets"
SHOWCASE_COUNT = 100


@dataclass(frozen=True)
class ShowcaseCase:
    """Описание одного из 100 демонстрационных домов."""

    index: int
    run_id: str
    style: str
    roof: RoofKind
    floors: int
    plan: str
    footprint: str
    is_procedural: bool
    mode: Mode
    window_desc: str
    door_desc: str
    text: str


_PRESET_PLANS: tuple[tuple[str, str], ...] = (
    ("01_compact_8x7.svg", "compact_rect"),
    ("02_wide_14x8.svg", "wide_rect"),
    ("03_square_10x10.svg", "square_rect"),
    ("04_barnhouse_15x7.svg", "long_barnhouse"),
    ("05_L_classic_12x10.svg", "l_classic"),
    ("06_L_large_14x11.svg", "l_large"),
    ("07_L_mirror_11x9.svg", "l_mirror"),
    ("08_U_courtyard_14x10.svg", "u_courtyard"),
    ("09_U_wide_16x10.svg", "u_wide"),
    ("10_T_manor_14x11.svg", "t_manor"),
    ("11_T_compact_11x9.svg", "t_compact"),
    ("12_bay_front_11x9.svg", "bay_front"),
    ("13_stepped_12x9.svg", "stepped_rect"),
    ("14_porch_recess_12x9.svg", "porch_recess"),
    ("15_cross_villa_13x13.svg", "cross_villa"),
)

_ALL_PLANS: tuple[tuple[str, str, bool], ...] = tuple(
    (name, fp, False) for name, fp in _PRESET_PLANS
) + tuple((p.filename, p.footprint, True) for p in PROCEDURAL_PLANS)


@dataclass(frozen=True)
class _StyleProfile:
    key: str
    label_ru: str
    roofs: tuple[RoofKind, ...]
    materials: tuple[str, ...]
    palettes: tuple[str, ...]
    decor: tuple[str, ...]
    allow_shutters: bool = True
    allow_casings: bool = True


_STYLES: tuple[_StyleProfile, ...] = (
    _StyleProfile(
        key="classic",
        label_ru="классический",
        roofs=(RoofKind.HIP, RoofKind.MANSARD, RoofKind.GABLE, RoofKind.HALF_HIP),
        materials=("штукатурка", "кирпич", "светлая штукатурка"),
        palettes=(
            "кремовые стены и тёмно-серая кровля",
            "белые стены и изумрудная кровля",
            "песочные стены и коричневая кровля",
        ),
        decor=("русты по углам", "пилястры", "щипец над входом"),
    ),
    _StyleProfile(
        key="modern",
        label_ru="модерн",
        roofs=(RoofKind.FLAT, RoofKind.SHED, RoofKind.FLAT, RoofKind.GABLE),
        materials=("штукатурка", "клинкер", "реечная обшивка"),
        palettes=(
            "белые стены и графитовая кровля",
            "тёмно-серые стены и чёрная кровля",
            "светло-серые стены и терракотовый акцент",
        ),
        decor=("без наличников и ставен", "стеклянные ограждения", "одноэтажное крыло"),
        allow_shutters=False,
        allow_casings=False,
    ),
    _StyleProfile(
        key="scandinavian",
        label_ru="скандинавский",
        roofs=(RoofKind.GABLE, RoofKind.SHED, RoofKind.HALF_HIP, RoofKind.FLAT),
        materials=("реечная обшивка", "брус", "сайдинг"),
        palettes=(
            "белые стены и чёрная кровля",
            "тёмно-синие стены и графитовая кровля",
            "светло-серые стены и тёмная кровля",
        ),
        decor=("труба камина", "одноэтажное крыло", "без ставен"),
    ),
    _StyleProfile(
        key="barnhouse",
        label_ru="барнхаус",
        roofs=(RoofKind.GABLE, RoofKind.SHED, RoofKind.GABLE, RoofKind.FLAT),
        materials=("реечная обшивка", "брус", "клинкер"),
        palettes=(
            "графитовые стены и чёрная кровля",
            "тёмно-серые стены и медная кровля",
            "натуральное дерево и чёрная кровля",
        ),
        decor=("без наличников и ставен", "высокая дымовая труба", "без водостока"),
        allow_shutters=False,
        allow_casings=False,
    ),
    _StyleProfile(
        key="chalet",
        label_ru="шале",
        roofs=(RoofKind.GABLE, RoofKind.HALF_HIP, RoofKind.HIP, RoofKind.GABLE),
        materials=("брус", "штукатурка", "сруб"),
        palettes=(
            "тёплое дерево и шоколадная кровля",
            "кремовая штукатурка с тёмным деревом",
            "охристые стены и графитовая кровля",
        ),
        decor=("фахверк", "камин с трубой", "щипец над входом"),
    ),
    _StyleProfile(
        key="russian",
        label_ru="русский",
        roofs=(RoofKind.GABLE, RoofKind.HIP, RoofKind.HALF_HIP, RoofKind.MANSARD),
        materials=("кирпич", "штукатурка", "брус"),
        palettes=(
            "красный кирпич и зелёная кровля",
            "охристые стены и бордовая кровля",
            "белые стены и тёмно-синяя кровля",
        ),
        decor=("резные наличники", "печная труба", "щипец над крыльцом"),
    ),
    _StyleProfile(
        key="russian_timber",
        label_ru="русский деревянный усадебный",
        roofs=(RoofKind.GABLE, RoofKind.HALF_HIP, RoofKind.MANSARD, RoofKind.HIP),
        materials=("сруб", "брус", "бревенчатый сруб"),
        palettes=(
            "золотистый сруб и тёмно-зелёная кровля",
            "тёплое дерево и бордовая кровля",
            "тёмное дерево и серая кровля",
        ),
        decor=("печная труба", "щипец над входом", "деревянная усадьба"),
    ),
    _StyleProfile(
        key="american",
        label_ru="американский фармхаус",
        roofs=(RoofKind.GABLE, RoofKind.HIP, RoofKind.HALF_HIP, RoofKind.MANSARD),
        materials=("сайдинг", "голландский сайдинг", "штукатурка"),
        palettes=(
            "белые стены и чёрная кровля",
            "серо-голубые стены и графитовая кровля",
            "кремовые стены и тёмно-зелёная кровля",
        ),
        decor=("щипец над крыльцом", "камин с трубой", "одноэтажный гараж"),
    ),
    _StyleProfile(
        key="craftsman",
        label_ru="крафтсман",
        roofs=(RoofKind.GABLE, RoofKind.HIP, RoofKind.HALF_HIP, RoofKind.SHED),
        materials=("сайдинг", "клинкер", "брус"),
        palettes=(
            "оливковые стены и коричневая кровля",
            "песочные стены и тёмно-серая кровля",
            "терракотовые стены и шоколадная кровля",
        ),
        decor=("щипец над входом", "камин", "одноэтажное крыло"),
    ),
    _StyleProfile(
        key="prairie",
        label_ru="прерии",
        roofs=(RoofKind.HIP, RoofKind.FLAT, RoofKind.SHED, RoofKind.HIP),
        materials=("нормандский кирпич", "штукатурка", "клинкер"),
        palettes=(
            "песочные стены и шоколадная кровля",
            "охристый кирпич и тёмно-коричневая кровля",
            "кремовые стены и графитовая кровля",
        ),
        decor=("одноэтажное крыло", "камин с трубой", "без ставен"),
        allow_shutters=False,
    ),
    _StyleProfile(
        key="mediterranean",
        label_ru="средиземноморский",
        roofs=(RoofKind.HIP, RoofKind.GABLE, RoofKind.HALF_HIP, RoofKind.MANSARD),
        materials=("штукатурка", "светлая штукатурка", "кирпич"),
        palettes=(
            "терракотовые стены и черепичная кровля",
            "тёплые песочные стены и оранжево-красная кровля",
            "кремовые стены и терракотовая кровля",
        ),
        decor=("русты по углам", "камин", "щипец над входом"),
    ),
    _StyleProfile(
        key="english",
        label_ru="английский георгианский",
        roofs=(RoofKind.HIP, RoofKind.HALF_HIP, RoofKind.MANSARD, RoofKind.GABLE),
        materials=("кирпич", "клинкер", "полуторный кирпич"),
        palettes=(
            "бордовый кирпич и графитовая кровля",
            "тёмно-красный кирпич и чёрная кровля",
            "песочный кирпич и серая кровля",
        ),
        decor=("пилястры", "камин с трубой", "русты по углам"),
    ),
)

_ROOF_RU: dict[RoofKind, str] = {
    RoofKind.FLAT: "плоской крышей",
    RoofKind.GABLE: "двускатной крышей",
    RoofKind.HIP: "вальмовой крышей",
    RoofKind.SHED: "односкатной крышей",
    RoofKind.MANSARD: "мансардной ломаной крышей",
    RoofKind.HALF_HIP: "полувальмовой крышей",
}

_FLOORS_RU: dict[int, str] = {
    1: "Одноэтажный",
    2: "Двухэтажный",
    3: "Трёхэтажный",
}

_WINDOWS: tuple[str, ...] = (
    "панорамными окнами без переплётов",
    "двустворчатыми окнами",
    "колониальными окнами с раскладкой",
    "окнами крафтсман с верхним переплётом",
    "окнами в стиле прерий с рамкой по периметру",
    "арочными окнами с веерным переплётом",
    "высокими окнами с верхней фрамугой",
)

_DOORS: tuple[str, ...] = (
    "гладкой входной дверью",
    "филёнчатой дверью",
    "двупольной парадной дверью",
    "дверью с боковыми стёклами",
    "стеклянной дверью крафтсман",
    "современной дверью с узким вертикальным стеклом",
    "скандинавской дверью со стеклом сверху",
    "арочной дощатой дверью",
    "колониальной дверью с фрамугой",
)

_SHUTTERS: tuple[str, ...] = (
    "филёнчатыми ставнями",
    "жалюзийными ставнями",
    "дощатыми ставнями",
    "ставнями с диагональной планкой",
    "без ставен",
)

_CASINGS: tuple[str, ...] = (
    "рамочными наличниками",
    "наличниками с треугольным сандриком",
    "лучковыми наличниками",
    "без наличников",
)

_CANOPIES: tuple[str, ...] = (
    "плоским козырьком над входом",
    "двускатным козырьком над входом",
    "козырьком на кронштейнах",
    "арочным козырьком",
    "навесом на столбах у входа",
)

_FLOOR_PATTERN: tuple[int, ...] = (2, 1, 2, 3, 2, 1, 2, 3, 1, 2)


def build_catalog() -> list[ShowcaseCase]:
    """Собрать детерминированный каталог ровно из 100 максимально разнообразных домов."""
    cases: list[ShowcaseCase] = []
    n_styles = len(_STYLES)
    n_plans = len(_ALL_PLANS)
    for idx in range(SHOWCASE_COUNT):
        style = _STYLES[idx % n_styles]
        style_occ = idx // n_styles
        # Взаимно простые шаги гарантируют равномерное покрытие планов, крыш, окон и дверей.
        plan_name, footprint, is_proc = _ALL_PLANS[(idx * 7 + style_occ) % n_plans]
        roof = style.roofs[(style_occ + idx) % len(style.roofs)]
        floors = _FLOOR_PATTERN[(idx + style_occ) % len(_FLOOR_PATTERN)]
        # Мансардная крыша органично смотрится на 1–2 этажах, башня 8×8 — на 2–3 этажах.
        if roof is RoofKind.MANSARD and floors == 3:
            floors = 2
        if footprint == "tower_square" and floors == 1:
            floors = 3
        window_desc = _WINDOWS[(idx * 3 + style_occ) % len(_WINDOWS)]
        door_desc = _DOORS[(idx * 5 + style_occ) % len(_DOORS)]
        material = style.materials[(style_occ + idx) % len(style.materials)]
        palette = style.palettes[(style_occ * 2 + idx) % len(style.palettes)]
        decor = style.decor[(style_occ + idx) % len(style.decor)]
        shutter = (
            _SHUTTERS[(idx * 2 + style_occ) % len(_SHUTTERS)]
            if style.allow_shutters
            else "без ставен"
        )
        casing = (
            _CASINGS[(idx + style_occ * 2) % len(_CASINGS)]
            if style.allow_casings
            else "без наличников"
        )
        canopy = _CANOPIES[(idx * 3 + style_occ) % len(_CANOPIES)]
        # ~30 % домов — режим blind (GPT ставит все проёмы с нуля), ~70 % — with_openings.
        mode = Mode.BLIND if idx % 10 in (2, 6, 9) else Mode.WITH_OPENINGS
        text = (
            f"{_FLOORS_RU[floors]} дом в стиле {style.label_ru}, {material}, {palette}, "
            f"с {_ROOF_RU[roof]}, {window_desc}, {door_desc}, {shutter}, {casing}, "
            f"{canopy}, {decor}"
        )
        run_id = f"sc-{idx + 1:03d}-{style.key}-{roof.value}-{floors}f-{footprint}"
        cases.append(
            ShowcaseCase(
                index=idx + 1,
                run_id=run_id,
                style=style.key,
                roof=roof,
                floors=floors,
                plan=plan_name,
                footprint=footprint,
                is_procedural=is_proc,
                mode=mode,
                window_desc=window_desc,
                door_desc=door_desc,
                text=text,
            )
        )
    return cases


SHOWCASE_CASES: tuple[ShowcaseCase, ...] = tuple(build_catalog())


def select_shard(
    cases: list[ShowcaseCase] | tuple[ShowcaseCase, ...],
    *,
    shard_index: int = 0,
    shard_count: int = 1,
    only: str | None = None,
) -> list[ShowcaseCase]:
    """Выбрать срез каталога для конкретного GPU-шарда или фильтра `--only`."""
    if shard_count < 1 or not (0 <= shard_index < shard_count):
        raise ValueError(f"Некорректный шард: {shard_index}/{shard_count}")
    selected = list(cases)
    if only:
        tokens = [tok.strip().lower() for tok in only.split(",") if tok.strip()]
        selected = [c for c in selected if any(tok in c.run_id.lower() for tok in tokens)]
    n = len(selected)
    start = (n * shard_index) // shard_count
    end = (n * (shard_index + 1)) // shard_count
    return selected[start:end]


def load_plan_svg(case: ShowcaseCase) -> str:
    """Прочитать SVG-план из встроенных пресетов или сгенерировать процедурный."""
    if case.is_procedural:
        return render_plan_svg(PROCEDURAL_BY_NAME[case.plan])
    return (PRESETS / case.plan).read_text(encoding="utf-8")


def _check_real_models(meta: dict) -> None:
    stub_name = LlmProvider.STUB.value
    step1_model = str(meta.get("step1_model", stub_name))
    step1_fallback = bool(meta.get("step1_fallback", False))
    layout = meta.get("layout") or {}
    step4_model = str(layout.get("model", stub_name))
    if step1_fallback or step1_model == stub_name:
        raise RuntimeError(
            f"Шаг 1 откатился на стаб (step1_model={step1_model!r}, fallback={step1_fallback})"
        )
    if step4_model == stub_name:
        raise RuntimeError(f"Шаг 4 откатился на стаб (step4_model={step4_model!r})")


def _with_seed(cfg: config.Config, seed: int) -> config.Config:
    layout_cfg = cfg.models.layout.model_copy(update={"seed": seed})
    models_cfg = cfg.models.model_copy(update={"layout": layout_cfg})
    return cfg.model_copy(update={"models": models_cfg})


def build_case(
    case: ShowcaseCase,
    out_dir: Path,
    cfg: config.Config,
    *,
    require_real_models: bool = False,
    max_seed_rounds: int = 4,
) -> dict[str, Any]:
    """Сгенерировать один дом, добиваясь чистого валидатора сменой seed при необходимости."""
    target = out_dir / case.run_id
    svg_text = load_plan_svg(case)
    base_seed = cfg.models.layout.seed + case.index * 17
    t0 = time.perf_counter()
    last_error = ""

    attempts_plan: list[tuple[Mode, int]] = [
        (case.mode, base_seed + rnd * 1000) for rnd in range(max_seed_rounds)
    ]
    if case.mode is Mode.WITH_OPENINGS:
        for extra in range(3):
            attempts_plan.append((Mode.BLIND, base_seed + (max_seed_rounds + extra) * 1000))

    for attempt_no, (mode, seed) in enumerate(attempts_plan, start=1):
        if target.exists():
            shutil.rmtree(target)
        run_cfg = _with_seed(cfg, seed)
        req = pipeline.PlanRun(plan=case.plan, text=case.text, mode=mode)
        try:
            pipeline.generate(req, svg_text, target, run_cfg)
        except ModelError as exc:
            last_error = f"ModelError(mode={mode.value}, seed={seed}): {exc}"
            continue
        meta = json.loads((target / pipeline.META).read_text(encoding="utf-8"))
        if require_real_models:
            _check_real_models(meta)
        violations_path = target / pipeline.VIOLATIONS
        viols_raw = (
            json.loads(violations_path.read_text(encoding="utf-8"))
            if violations_path.is_file()
            else []
        )
        n_errors = sum(1 for v in viols_raw if v.get("severity") == Severity.ERROR.value)
        n_warnings = sum(1 for v in viols_raw if v.get("severity") == Severity.WARNING.value)
        sheet = pipeline.read_sheet(target)
        if sheet is None:
            last_error = f"sheet.json отсутствует после попытки {attempt_no}"
            continue
        if n_errors == 0:
            elapsed = round(time.perf_counter() - t0, 2)
            layout = meta.get("layout") or {}
            return {
                "index": case.index,
                "run_id": case.run_id,
                "ok": True,
                "target_style": case.style,
                "actual_style": str(sheet.spec.style),
                "target_roof": case.roof.value,
                "actual_roof": str(sheet.spec.roof.kind),
                "target_floors": case.floors,
                "actual_floors": int(sheet.spec.floors),
                "plan": case.plan,
                "footprint": case.footprint,
                "is_procedural": case.is_procedural,
                "mode": mode.value,
                "seed": seed,
                "seed_round": attempt_no,
                "step1_model": meta.get("step1_model", "stub"),
                "step1_fallback": bool(meta.get("step1_fallback", False)),
                "step4_model": layout.get("model", "stub"),
                "errors": n_errors,
                "warnings": n_warnings,
                "sides": len(sheet.facades),
                "openings": sum(
                    1 for side in sheet.facades for el in side.elements if el.cls in OPENINGS
                ),
                "elapsed_s": elapsed,
                "text": case.text,
            }
        last_error = f"validator errors={n_errors} (mode={mode.value}, seed={seed})"

    raise RuntimeError(
        f"Не удалось получить чистый дом {case.run_id} "
        f"за {len(attempts_plan)} попыток: {last_error}"
    )


def write_gallery_html(out_dir: Path, records: list[dict[str, Any]]) -> Path:
    """Собрать автономную HTML-витрину со всеми сгенерированными домами и фильтрами."""
    styles = sorted({str(r["actual_style"]) for r in records})
    roofs = sorted({str(r["actual_roof"]) for r in records})
    cards: list[str] = []
    for rec in sorted(records, key=lambda r: int(r["index"])):
        run_id = str(rec["run_id"])
        style = str(rec["actual_style"])
        roof = str(rec["actual_roof"])
        floors = str(rec["actual_floors"])
        footprint = str(rec["footprint"])
        svg_rel = f"{run_id}/06_sheet.svg"
        subtitle = f"{html.escape(roof)} · {html.escape(floors)} эт. · {html.escape(footprint)}"
        cards.append(
            f'<article class="card" data-style="{html.escape(style)}" '
            f'data-roof="{html.escape(roof)}" data-floors="{html.escape(floors)}">'
            f'<a href="{html.escape(svg_rel)}" target="_blank">'
            f'<img src="{html.escape(svg_rel)}" loading="lazy" alt="{html.escape(run_id)}"></a>'
            f'<div class="meta"><strong>#{int(rec["index"]):03d} {html.escape(style)}</strong>'
            f"<span>{subtitle}</span>"
            f"<p>{html.escape(str(rec['text']))}</p></div></article>"
        )
    style_opts = "".join(
        f'<option value="{html.escape(s)}">{html.escape(s)}</option>' for s in styles
    )
    roof_opts = "".join(
        f'<option value="{html.escape(r)}">{html.escape(r)}</option>' for r in roofs
    )
    doc = f"""<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><title>GenFacade Showcase — {len(records)} домов</title>
<style>
body{{font-family:system-ui,sans-serif;margin:0;background:#f5f5f7;color:#111}}
header{{
  position:sticky;top:0;background:#fff;padding:14px 20px;border-bottom:1px solid #ddd;
  display:flex;gap:12px;align-items:center;flex-wrap:wrap;z-index:10;
}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(340px,1fr));gap:16px;padding:20px}}
.card{{
  background:#fff;border-radius:10px;overflow:hidden;
  box-shadow:0 1px 4px rgba(0,0,0,.08);display:flex;flex-direction:column;
}}
.card img{{
  width:100%;height:220px;object-fit:contain;background:#fafafa;border-bottom:1px solid #eee;
}}
.meta{{padding:10px 12px;font-size:13px}}
.meta span{{display:block;color:#555;margin-top:2px}}
.meta p{{margin:6px 0 0;color:#333;font-size:12px;line-height:1.35}}
select{{padding:6px 10px;border-radius:6px;border:1px solid #ccc}}
</style></head><body>
<header><strong>GenFacade Showcase ({len(records)} домов)</strong>
<select id="f-style"><option value="">Все стили</option>{style_opts}</select>
<select id="f-roof"><option value="">Все крыши</option>{roof_opts}</select>
<select id="f-floors">
  <option value="">Любая этажность</option>
  <option value="1">1 эт.</option>
  <option value="2">2 эт.</option>
  <option value="3">3 эт.</option>
</select>
<span id="cnt">{len(records)} показано</span></header>
<main class="grid">{"".join(cards)}</main>
<script>
const cards=[...document.querySelectorAll('.card')];
function filt(){{
  const s=document.getElementById('f-style').value;
  const r=document.getElementById('f-roof').value;
  const f=document.getElementById('f-floors').value;
  let n=0;
  for(const c of cards){{
    const ok=(!s||c.dataset.style===s)&&(!r||c.dataset.roof===r)&&(!f||c.dataset.floors===f);
    c.style.display=ok?'':'none'; if(ok) n++;
  }}
  document.getElementById('cnt').textContent=n+' показано';
}}
for(const id of ['f-style','f-roof','f-floors']) document.getElementById(id).onchange=filt;
</script></body></html>
"""
    gallery = out_dir / "index.html"
    gallery.write_text(doc, encoding="utf-8")
    return gallery


def merge_shards(shard_dirs: list[Path], out_dir: Path) -> dict[str, Any]:
    """Объединить несколько папок шардов в один набор с единым `manifest.json` и `index.html`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    all_records: dict[str, dict[str, Any]] = {}
    for shard_dir in shard_dirs:
        manifests = sorted(shard_dir.glob("*manifest.json"))
        if not manifests:
            raise FileNotFoundError(f"В {shard_dir} не найден manifest.json")
        for manifest_path in manifests:
            payload = json.loads(manifest_path.read_text(encoding="utf-8"))
            for rec in payload.get("houses", []):
                run_id = str(rec["run_id"])
                src = shard_dir / run_id
                dst = out_dir / run_id
                if src.is_dir():
                    if dst.exists():
                        shutil.rmtree(dst)
                    shutil.copytree(src, dst)
                all_records[run_id] = rec
    ordered = sorted(all_records.values(), key=lambda r: int(r["index"]))
    summary = _summarize(ordered)
    (out_dir / "manifest.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    write_gallery_html(out_dir, ordered)
    return summary


def _summarize(records: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "count": len(records),
        "clean": sum(1 for r in records if int(r.get("errors", 0)) == 0),
        "styles": dict(Counter(str(r["actual_style"]) for r in records)),
        "roofs": dict(Counter(str(r["actual_roof"]) for r in records)),
        "floors": dict(Counter(int(r["actual_floors"]) for r in records)),
        "modes": dict(Counter(str(r["mode"]) for r in records)),
        "step1_models": dict(Counter(str(r["step1_model"]) for r in records)),
        "step4_models": dict(Counter(str(r["step4_model"]) for r in records)),
        "houses": records,
    }


def _print_dry_run(cases: list[ShowcaseCase]) -> None:
    print(f"Выбрано кейсов: {len(cases)} (всего в каталоге: {len(SHOWCASE_CASES)})")
    print("Стили:", dict(Counter(c.style for c in cases)))
    print("Крыши:", dict(Counter(c.roof.value for c in cases)))
    print("Этажи:", dict(Counter(c.floors for c in cases)))
    print("Режимы:", dict(Counter(c.mode.value for c in cases)))
    print(
        "Планы:",
        f"пресетов={sum(1 for c in cases if not c.is_procedural)}, "
        f"процедурных={sum(1 for c in cases if c.is_procedural)}, "
        f"уникальных форм={len({c.footprint for c in cases})}",
    )
    for c in cases:
        tag = "PROC" if c.is_procedural else "PRES"
        print(f"{c.index:3d}. [{tag}] [{c.mode.value:13}] {c.run_id:50} | {c.text[:90]}")


def _parse_args() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Генерация демонстрационного набора из 100 домов.")
    parser.add_argument("--out-dir", type=Path, default=Path("outputs/showcase100"))
    parser.add_argument("--config", type=Path, default=None, help="Папка с models.toml.")
    parser.add_argument("--shard-index", type=int, default=0)
    parser.add_argument("--shard-count", type=int, default=1)
    parser.add_argument(
        "--only", type=str, default=None, help="Фильтр по подстроке run_id через запятую."
    )
    parser.add_argument(
        "--stub", action="store_true", help="Отключить QLoRA (быстрая проверка на CPU)."
    )
    parser.add_argument(
        "--require-real-models", action="store_true", help="Падать при откате на стаб."
    )
    parser.add_argument("--max-seed-rounds", type=int, default=4)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--merge-dirs", type=Path, nargs="+", default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parse_args().parse_args(argv)
    if args.merge_dirs:
        summary = merge_shards(args.merge_dirs, args.out_dir)
        print(f"Объединено {summary['count']} домов (чистых: {summary['clean']}) -> {args.out_dir}")
        return 0

    cases = select_shard(
        SHOWCASE_CASES,
        shard_index=args.shard_index,
        shard_count=args.shard_count,
        only=args.only,
    )
    if args.dry_run:
        _print_dry_run(cases)
        return 0

    if args.stub:
        os.environ[ADAPTER_ENV_VAR] = ""
    cfg = config.load(args.config) if args.config else config.load()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = []
    t_all = time.perf_counter()
    for pos, case in enumerate(cases, start=1):
        rec = build_case(
            case,
            args.out_dir,
            cfg,
            require_real_models=args.require_real_models,
            max_seed_rounds=args.max_seed_rounds,
        )
        records.append(rec)
        print(
            f"[{pos}/{len(cases)}] {case.run_id}: style={rec['actual_style']} "
            f"roof={rec['actual_roof']} {rec['actual_floors']}f "
            f"step1={rec['step1_model']} step4={rec['step4_model']} "
            f"err={rec['errors']} ({rec['elapsed_s']}s)",
            flush=True,
        )

    summary = _summarize(records)
    summary["shard_index"] = args.shard_index
    summary["shard_count"] = args.shard_count
    summary["total_elapsed_s"] = round(time.perf_counter() - t_all, 2)
    manifest_name = (
        f"shard_{args.shard_index}_manifest.json" if args.shard_count > 1 else "manifest.json"
    )
    (args.out_dir / manifest_name).write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    write_gallery_html(args.out_dir, records)
    print(
        f"Готово: {summary['count']} домов (чистых: {summary['clean']}) "
        f"за {summary['total_elapsed_s']}s -> {args.out_dir}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
