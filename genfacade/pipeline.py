"""Конвейер и его трасса: выход каждого шага — в папку прогона
(`generation: Конвейер из семи шагов`, `generation: Трасса шагов`).

`generate`: SVG-план GenPlan + текст → шаги 1–6, у каждого JSON и SVG. Смотрелка и CLI читают
одно и то же — папку прогона с `meta.json`, где перечислены шаги и файлы. Прогон, остановленный
отказом (план отклонён, модель не ответила), тоже пишет `meta.json`: шаги до отказа и причину.
"""

import base64
import json
import math
import os
import re
import shutil
from collections import Counter
from collections.abc import Callable, Iterator
from datetime import datetime
from importlib.metadata import version
from itertools import islice
from pathlib import Path
from typing import NamedTuple

import numpy
from pydantic import BaseModel

from genfacade import (
    accent_repair,
    dormers,
    edit,
    edit_summary,
    entrance_gable,
    levels,
    native_edit,
    part_roofs,
    parts,
    revisions,
    roof,
    run_opening_repair,
    window_repair,
)
from genfacade.config import Config, LayoutModel, Parts
from genfacade.metrics import blind_density, realism
from genfacade.models import bridge, step1_lora, step1_reference, stub
from genfacade.models.step1_schema import Step1Patch, Step1Response
from genfacade.models.stub import ModelError
from genfacade.plan import mesh3d
from genfacade.plan.genplan_svg import PlanError
from genfacade.plan.preprocess import preprocess
from genfacade.render.plan_svg import plan_svg
from genfacade.render.preview import to_png
from genfacade.render.spec_svg import spec_svg
from genfacade.render.svg import sheet_svg
from genfacade.revision import git_sha
from genfacade.schema import (
    FacadeSheet,
    HouseScore,
    HouseSpec,
    Mode,
    Plan,
    Refusal,
    Rule,
    Severity,
    SideFacade,
    Violation,
)
from genfacade.snap import snap
from genfacade.token_error import TokenError
from genfacade.unfold import unfold
from genfacade.validate import errors, validate, validate_svg

SPEC, PLAN_SVG, UNFOLD, LAYOUT, SNAPPED, SHEET = (
    "01_spec.json", "02_plan.svg", "03_unfold.svg", "04_layout.svg", "05_snapped.svg",
    "06_sheet.svg")
SPEC_SVG, PLAN_JSON, UNFOLD_JSON, LAYOUT_JSON, SNAPPED_JSON, SHEET_JSON = (
    "01_spec.svg", "02_plan.json", "03_unfold.json", "04_layout.json", "05_snapped.json",
    "sheet.json")
REQUEST, INPUT_PLAN, VIOLATIONS, PREVIEW, META = (
    "request.json", "input_plan.svg", "violations.json", "preview.png", "meta.json")

RASTER_SUFFIXES = frozenset({".png", ".jpg", ".jpeg"})
INPUT_OBJ = "input_model.obj"
OBJ_DIR = "obj_export"


class Step(NamedTuple):
    """Шаг схемы в трассе: поля — как в meta.json, их читает смотрелка; файла, которого
    прогон не написал (остановлен отказом раньше), в meta.json нет — там None."""

    n: int
    title: str
    file: str | None  # что шаг показывает в смотрелке
    json: str | None = None  # выход шага (`generation: Трасса шагов`): JSON…
    svg: str | None = None   # …и SVG


FILE_FIELDS = ("file", "json", "svg")  # поля Step с именами файлов

# Семь шагов схемы (docs/assets/facade-modules.png); седьмой — позже, вместе с Егором.
STEPS = (
    Step(1, "Параметры дома", SPEC, SPEC, SPEC_SVG),
    Step(2, "План", PLAN_SVG, PLAN_JSON, PLAN_SVG),
    Step(3, "Развёртка", UNFOLD, UNFOLD_JSON, UNFOLD),
    Step(4, "Раскладка стен", LAYOUT, LAYOUT_JSON, LAYOUT),
    Step(5, "Сетка и проверка", SNAPPED, SNAPPED_JSON, SNAPPED),
    Step(6, "Лист фасадов", SHEET, SHEET_JSON, SHEET),
)
# Отказы прогона: код и текст — в CLI, в смотрелке и в meta.json одинаково (Refused.record).
REFUSALS = (PlanError, ModelError)
RUN_ID = re.compile(r"^[\w.-]+$")  # имя папки прогона: без / и .., чтобы не выйти из runs_dir


class PlanRun(BaseModel):
    """Запрос на прогон (спека task, «Запрос»): план — имя или путь, откуда он пришёл.

    seed запроса нет: попытки модели идут с seed из config/models.toml, какой сработал —
    в meta.json («layout»).
    """

    plan: str
    text: str
    mode: Mode = Mode.WITH_OPENINGS


def new_run_dir(runs_dir: Path, name: str) -> Path:
    """Свободная папка <время>-<имя>; два запуска в одну секунду получают суффикс."""
    base = f"{datetime.now():%Y%m%d-%H%M%S}-{re.sub(r'[^\w.-]', '_', name)}"
    out, n = runs_dir / base, 2
    while out.exists():
        out, n = runs_dir / f"{base}-{n}", n + 1
    return out


def generate(req: PlanRun, svg: str | Path, out: Path, cfg: Config, *,
             extra_meta: dict | None = None,
             ref_photo: tuple[bytes, str] | None = None) -> Path:
    """Вход — текст SVG или путь к OBJ (и опциональный фото-референс).
    Новая генерация заменяет трассу и историю."""
    out.mkdir(parents=True, exist_ok=True)
    with revisions.locked(out):
        with revisions.staging(out, _trace_files(out)) as stage:
            try:
                _generate(req, svg, stage, cfg, extra_meta or {}, ref_photo=ref_photo)
            except REFUSALS as exc:
                # Отказ тоже публикует свою трассу, без листа предыдущего поколения.
                refusal = exc
            else:
                refusal = None
        if refusal is not None:
            raise refusal
    return out


def save_reference_photo(out: Path, photo_bytes: bytes, filename: str,
                         version_num: int = 1) -> str:
    """Сохранить фото-референс под версионным именем и продублировать в `reference.<ext>`."""
    ext = Path(filename).suffix.lower()
    if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
        ext = ".jpg"
    versioned = f"reference_v{version_num:03d}{ext}"
    (out / versioned).write_bytes(photo_bytes)
    (out / f"reference{ext}").write_bytes(photo_bytes)
    return versioned


def _generate(req: PlanRun, svg: str | Path, out: Path, cfg: Config, extra: dict, *,
              ref_photo: tuple[bytes, str] | None = None) -> None:
    if isinstance(svg, Path):
        req = req.model_copy(update={"mode": Mode.BLIND})
        shutil.copyfile(svg, out / INPUT_OBJ)
        extra = {**extra, "source_obj": svg.name, "input_obj": INPUT_OBJ}
    else:
        (out / INPUT_PLAN).write_text(svg)
    (out / REQUEST).write_text(req.model_dump_json(indent=2))
    base = {"source": req.plan, "input": REQUEST, "plan_input": INPUT_PLAN,
            "request": req.model_dump(), **extra}
    done: list[int] = []
    try:
        bare, response = _prepare(req, svg, out, cfg, done, ref_photo=ref_photo)
        fallback = response is not None and response.fallback
        label = os.environ.get("GENFACADE_STEP1_LABEL", "qlora-v3")
        if session := bridge.current.get():
            label = session.label
        base["step1_model"] = label if response and not fallback else "stub"
        base["step1_fallback"] = fallback
        result = layout(bare, req, cfg, mesh=isinstance(svg, Path))
        checked = _layout_response(result, response, cfg)
    except REFUSALS as e:
        write_meta(out, cfg, {**base, "steps": _steps(done), "refusal": e.record()})
        raise
    raw, sheet, violations, trace = checked
    _write(out, 4, raw, sheet_svg(raw, cfg, violations=[], annotations=False))
    _write(out, 5, sheet, sheet_svg(sheet, cfg, violations=violations, annotations=False))
    reply = edit_summary.created(sheet, cfg) if response else "Исходная версия дома."
    prompt_label = req.text
    ref_file = None
    if ref_photo is not None:
        photo_bytes, filename = ref_photo
        ref_file = save_reference_photo(out, photo_bytes, filename, version_num=1)
        base["reference_image"] = ref_file
        prompt_label = f"📷 {filename}" + (f": {req.text.strip()}" if req.text.strip() else "")
    message = revisions.entry(prompt_label, reply,
                              response.unsupported if response else [])
    if ref_file:
        message["reference_file"] = ref_file
    history = revisions.initial(message)
    base.update(steps=_steps([*done, 4, 5, 6]), layout=trace,
                **_validation(out, violations), **_identity(history))
    if isinstance(svg, Path):
        export_obj(sheet, cfg, out / OBJ_DIR, out / INPUT_OBJ)
    finish(sheet, out, cfg, base)
    revisions.record(out, history, out / SHEET_JSON)


def export_obj(sheet: FacadeSheet, cfg: Config, target: Path, source: Path | None):
    from genfacade.render.obj_export import MeshSource, apply_facades_to_obj

    return apply_facades_to_obj(sheet, cfg, target, MeshSource(source) if source else None)


def _identity(history: dict) -> dict:
    return {"generation_id": history["generation_id"], "revision": history["current"]}


def _validation(out: Path, violations: list[Violation]) -> dict:
    revisions.write_json(out / VIOLATIONS, [v.model_dump() for v in violations])
    count = len(errors(violations))
    return {"violations": VIOLATIONS, "errors": count, "warnings": len(violations) - count}


def _trace_files(out: Path) -> set[Path]:
    """Файлы прогона для замены при повторном CLI -o, включая выгрузки меша."""
    steps = {getattr(s, k) for s in STEPS for k in FILE_FIELDS}
    files = {Path(name) for name in steps | {VIOLATIONS, PREVIEW, META}}
    snapshots = {p.relative_to(out) for p in (out / revisions.VERSIONS).glob("v*.json")
                 if p.stem[1:].isdigit()}
    exports = {p.relative_to(out) for pattern in ("wall_*.png", "wall_*.svg", "house.obj",
                                                  "house.mtl")
               for p in (out / OBJ_DIR).glob(pattern) if p.is_file()}
    return files | snapshots | exports | {revisions.HISTORY, Path(INPUT_OBJ), Path(INPUT_PLAN)}


def _write(out: Path, n: int, model: BaseModel, svg: str) -> None:
    """Выход шага n: JSON и SVG (`generation: Трасса шагов`)."""
    step = STEPS[n - 1]
    if step.json is None or step.svg is None:  # шаги 1–6 пишут оба файла
        raise ValueError(f"шаг {n}: у шага нет JSON или SVG в схеме")
    (out / step.json).write_text(model.model_dump_json(indent=2))
    (out / step.svg).write_text(svg)


class Checked(NamedTuple):
    """Шаги 4–5: ответ модели, он же после привязки, нарушения и как он получен (в meta.json)."""

    raw: FacadeSheet
    sheet: FacadeSheet
    violations: list[Violation]
    layout: dict


def layout(bare: FacadeSheet, req: PlanRun, cfg: Config, model=None, *,
           mesh: bool = False) -> Checked:
    """Шаги 4–5. Обученная модель (config/models.toml), если чекпойнт есть, иначе стаб.
    Брак модели — ответ не разобран или ошибка валидатора — генерация заново с новым seed
    (`generation: Брак — заново`), с `wall_retry` — только бракованной стены; из best_of годных
    ответов берётся самый правдоподобный (gf#213). Стаб детерминирован, его не повторяем.
    model — своя модель того же интерфейса (`prompt`, `answers`, `path`): так на этих шагах
    отвечает LLM базового подхода (`genfacade/llm.py`), и ответ ей проверяют те же привязка и
    валидатор."""
    if model is None and (session := bridge.current.get()):
        result = bridge.LayoutResult.model_validate(session.request(
            "/layout", bare=bare.model_dump(mode="json"), request=req.model_dump(mode="json")))
        return Checked(result.raw, result.sheet, result.violations, result.layout)
    settings = cfg.models.layout
    label = str(settings.checkpoint) if model is None else str(model.path)
    model = trained_model(settings) if model is None else model

    def one(sheet: FacadeSheet) -> Checked:
        if model is None:
            context = stub.LayoutContext(sheet.spec, req.mode, req.text)
            raw = stub.mesh_layout(sheet) if mesh else stub.layout_all(sheet, context)
            return _check(raw, cfg, {"model": "stub", "attempts": []})
        trace = {"model": label, "attempts": []}
        if (settings.window_repair or settings.accent_repair) and parts.stepped(bare):
            trace["part"] = True
        return _model_layout(sheet, req, cfg, model, trace)

    if parts.stepped(bare):
        return _layout_parts(bare, cfg, one, from_stub=model is None)
    return one(bare)


def _model_layout(bare: FacadeSheet, req: PlanRun, cfg: Config, model, trace: dict) -> Checked:
    settings = cfg.models.layout
    good = list(islice(_good(model, model.prompt(bare, req.mode, cfg), bare, cfg, trace),
                       settings.best_of))
    if not good:
        raise ModelError(Refusal.MODEL_NO_ANSWER,
                         f"за {len(trace['attempts'])} попыток нет годного ответа; причины — "
                         f"{_reasons(trace['attempts'])}", trace["attempts"])
    return good[0] if len(good) == 1 else _likeliest(good, Path(req.plan).stem, cfg, req.mode)


def _layout_parts(bare: FacadeSheet, cfg: Config, one: Callable[[FacadeSheet], Checked],
                  *, from_stub: bool) -> Checked:
    """Шаги 4–5 для дома из частей разной высоты (gf#322): участки части одной этажности — «дом»
    для модели (она видит стены с параметрами своей части, как прямоугольный дом), ответы
    собираются на стены дома, привязка и валидатор — по сборке."""
    subs = parts.sub_sheets(bare)
    done: dict[int, Checked] = {}
    try:
        for floors, (sub, _) in subs.items():
            done[floors] = one(sub)
    except ModelError as exc:
        if cfg.models.layout.measure_layout:
            exc.attempts[:0] = [a for c in done.values() for a in c.layout["attempts"]]
        raise
    items = {floors: pcs for floors, (_, pcs) in subs.items()}
    raw = parts.merge(bare, {n: c.raw for n, c in done.items()}, items)
    sheet = levels.run_levels(parts.merge(bare, {n: c.sheet for n, c in done.items()}, items),
                              cfg.checks)
    trace = {"model": next(iter(done.values())).layout["model"],
             "attempts": [a for c in done.values() for a in c.layout["attempts"]],
             "parts": {str(n): c.layout for n, c in done.items()}}
    violations = validate(sheet, cfg.checks)
    bad = errors(violations)
    if bad and not from_stub and cfg.models.layout.run_opening_repair:
        sheet, opening_trace = run_opening_repair.repair(sheet, cfg)
        if trace["attempts"]:
            trace["attempts"][-1]["run_opening_repair"] = opening_trace
        if opening_trace["applied"]:
            violations = validate(sheet, cfg.checks)
            bad = errors(violations)
    if not bad and any(a.get("repair", {}).get("accepted_steps") for a in trace["attempts"]):
        bad = _assembled_svg_errors(sheet, cfg)
    if bad and not from_stub:
        trace["attempts"].append({"error": _rejected(bad)})
        raise ModelError(Refusal.MODEL_NO_ANSWER,
                         f"после сборки частей остался брак: {_rejected(bad)}", trace["attempts"])
    return Checked(raw, sheet, violations, trace)


def _assembled_svg_errors(sheet: FacadeSheet, cfg: Config) -> list[Violation]:
    try:
        svg = sheet_svg(sheet, cfg, annotations=False)
    except (ValueError, KeyError) as exc:
        return [Violation(rule=Rule.SVG_PARSE, severity=Severity.ERROR,
                          message=f"не построен SVG сборки: {exc}")]
    return errors(validate_svg(svg, sheet, cfg.checks))


def _good(model, prompt, bare: FacadeSheet, cfg: Config, trace: dict) -> Iterator[Checked]:
    """Годные ответы модели по очереди, до attempts раундов. Раунд k — seed + k: бракованные
    стены прошлого раунда — с ошибкой валидатора и та, на которой ответ не разобрался
    (`TokenError.wall`, gf#294) — досэмплируются (`wall_retry`), недостающие до best_of
    ответы — одной пачкой (`Layout.answers`). При best_of = 1 раунд — одна попытка, как до
    gf#213."""
    settings, redo, found = cfg.models.layout, [], 0
    for seed in range(settings.seed, settings.seed + settings.attempts):
        got = [(_redone(model, prompt, bare, old, wall, seed, cfg), wall) for old, wall in redo]
        need = settings.best_of - found - len(redo)
        fresh = model.answers(prompt, bare, seed, cfg, need) if need > 0 else []
        redo = []
        for answer, wall in got + [(a, None) for a in fresh]:
            result, bad = _attempt(answer, {"seed": seed, "wall": wall}, cfg, trace)
            if result is not None and not bad:
                found += 1
                yield result
            elif settings.wall_retry and (at := _failed_wall(answer, bad)) is not None:
                redo.append((answer, at))


def _redone(model, prompt, bare: FacadeSheet, old, wall: int, seed: int, cfg: Config):
    try:
        return model.redo(prompt, bare, old, wall, seed, cfg)
    except TokenError as e:
        return e


def _attempt(answer, attempt: dict, cfg: Config,
             trace: dict) -> tuple[Checked | None, list[Violation]]:
    """Попытка в трассу: ответ не разобран (TokenError) или ошибки валидатора — причина."""
    if attempt["wall"] is None:
        del attempt["wall"]
    trace["attempts"].append(attempt)
    if isinstance(answer, TokenError):
        attempt["error"] = f"ответ не разобран: {answer}"
        _name_wall(attempt, answer, [])
        if answer.words:  # датчик обрыва (gf#257): чем ответ занял окно модели
            attempt["words"] = " ".join(answer.words)
        return None, []
    result = _check(answer.sheet, cfg, trace)
    bad = errors(result.violations)
    settings = cfg.models.layout
    repairs = ((settings.window_repair and bool(bad), "repair", window_repair.repair),
               (settings.accent_repair, "accent_repair", accent_repair.repair))
    for enabled, key, correct in repairs:
        if not enabled:
            continue
        sheet, attempt[key] = correct(result.sheet, cfg, part=trace.get("part", False))
        if sheet is not result.sheet:
            result = result._replace(sheet=sheet, violations=validate(sheet, cfg.checks))
            bad = errors(result.violations)
    attempt["error"] = _rejected(bad) if bad else None
    _name_wall(attempt, answer, bad)
    return result, bad


def _name_wall(attempt: dict, answer, bad: list[Violation]) -> None:
    """Стена, на которой попытка забракована, — в трассу («bad_wall»); стену не определить —
    поля нет."""
    if (at := _failed_wall(answer, bad)) is not None:
        attempt["bad_wall"] = at


def _failed_wall(answer, bad: list[Violation]) -> int | None:
    """Стена, которую досэмплировать, или None — брак всего ответа: ответ не разобран на
    стене `TokenError.wall`, иначе первая стена с ошибкой валидатора."""
    if isinstance(answer, TokenError):
        return answer.wall
    return _bad_wall(bad, answer.sheet) if bad else None


def _bad_wall(bad: list[Violation], sheet: FacadeSheet) -> int | None:
    """Номер стены в ответе (порядок `sheet.facades`), на которой первая ошибка; ошибка не
    на стене (угол) — None: досэмплировать надо весь дом."""
    sides = [v.side for v in bad if v.side is not None]
    if len(sides) != len(bad) or any(v.rule is Rule.CORNER for v in bad):
        return None
    order = [f.side.index for f in sheet.facades]
    return min(order.index(s) for s in sides)


def _likeliest(good: list[Checked], name: str, cfg: Config, mode: Mode) -> Checked:
    """Годный ответ с наибольшей оценкой дома `house_score` против домов эталона, кроме дома
    name (`metrics.realism.house_scores`, gf#210, gf#245); в трассу — обе оценки каждого ответа.
    Глухой режим (gf#270): к оценке добавляется плотность окон на стену — полупустые стены
    проигрывают нормально остеклённым (`blind_density_weight`, 0 — выбор как до неё). Эталона
    нет или оценки дома нет — выбор по одной добавке; добавка выключена — первый годный."""
    ref, settings = _reference(cfg, name), cfg.metrics.realism
    scores = [realism.house_scores(realism.walls([g.sheet], settings), ref, settings)
              if len(ref) else {} for g in good]
    bonus = _blind_bonus(good, cfg) if mode is Mode.BLIND else None
    chosen = [s.get(settings.house_score) for s in scores]
    keys = _selection_keys(chosen, bonus, cfg.models.layout.blind_density_weight)
    best = max(range(len(good)), key=lambda i: keys[i])
    good[best].layout["scores"] = {k: [s.get(k) for s in scores] for k in HouseScore}
    if bonus is not None:
        good[best].layout["blind_density"] = {
            "target": cfg.models.layout.blind_target_windows_per_wall, "bonus": bonus}
    good[best].layout["chosen"] = best
    return good[best]


def _blind_bonus(good: list[Checked], cfg: Config) -> list[float] | None:
    """Добавка плотности окон к оценке дома каждого годного ответа; None — вес 0, добавки нет."""
    weight = cfg.models.layout.blind_density_weight
    if weight <= 0:
        return None
    target = cfg.models.layout.blind_target_windows_per_wall
    return [blind_density.house_density_score(g.sheet, target) for g in good]


def _selection_keys(chosen: list[float | None], bonus: list[float] | None,
                    weight: float) -> list[float]:
    """Ключи выбора: оценка дома плюс добавка; оценки дома нет — конечная добавка вместо -inf."""
    keys = []
    for i, base in enumerate(chosen):
        if bonus is None:
            keys.append(-math.inf if base is None else base)
        elif base is None:
            keys.append(weight * bonus[i])
        else:
            keys.append(base + weight * bonus[i])
    return keys


_houses: dict[tuple, dict[str, numpy.ndarray]] = {}


def _reference(cfg: Config, without: str) -> numpy.ndarray:
    """Стены домов [layout.reference], кроме дома without; дома читаются раз на процесс."""
    from genfacade.datasets import store

    ref = cfg.models.layout.reference
    key = (cfg.data.paths.samples_dir.resolve(), ref.source, ref.split)
    if key not in _houses:
        houses = store.houses(ref.source, ref.split, 0, cfg)
        _houses[key] = {n: realism.walls([s], cfg.metrics.realism) for n, s in houses.items()}
    rest = [w for n, w in _houses[key].items() if n != without and len(w)]
    return numpy.vstack(rest) if rest else numpy.empty((0, 0))


def trained_model(settings: LayoutModel):
    """Обученная модель шага 4 или None, если чекпойнта нет. Тесты подменяют эту функцию:
    конвейер не зависит от файлов на диске."""
    if not settings.checkpoint.is_file():
        return None
    # torch — в группе [train]: без обученной модели конвейер его не тянет.
    from genfacade.models import layout

    return layout.load(settings)


def _check(raw: FacadeSheet, cfg: Config, trace: dict) -> Checked:
    sheet = snap(raw, cfg.checks)
    return Checked(raw, sheet, validate(sheet, cfg.checks), trace)


def _reasons(attempts: list[dict]) -> str:
    """Причины всех попыток отказа счётчиком, частые — первыми: на GPU сбой бывает не в
    последней попытке (gf#257), а трасса хранила только её."""
    counts = Counter(a["error"] for a in attempts)
    return "; ".join(f"{reason} × {n}" for reason, n in counts.most_common())


def _rejected(bad: list[Violation]) -> str:
    return f"ошибок валидатора {len(bad)}, первая — {bad[0].rule}: {bad[0].message}"


def walls(spec: HouseSpec, plan: Plan, rule: Parts | None = None) -> FacadeSheet:
    """Шаг 3: пустые стены всех сторон плана, без крыши: прямоугольники, а у дома из частей
    разной высоты — ступенями (`parts.py`). rule — правило генерации: какие крылья ниже главного,
    если текст молчит, и крыши пристроек (`part_roofs.py`); без него — только по
    `spec.wing_floors` и с крышей дома на всех частях (синтетика и разметка делят дом и ставят
    крыши частей сами); щипец над входом — по слову текста (`entrance_gable.py`)."""
    wall_runs = parts.runs(spec, plan, rule)
    # крылья лист хранит у любого непрямоугольного контура: крыша у крыла своя, даже когда высоты
    # одни и участков у сторон нет (gf#431)
    sheet = unfold(FacadeSheet(
        spec=spec, wings=parts.sheet_wings(plan) if plan.wings else [],
        facades=[SideFacade(side=s, runs=r) for s, r in zip(plan.sides, wall_runs, strict=True)]))
    if rule is not None:
        sheet = entrance_gable.chosen(part_roofs.chosen(sheet, rule), rule)
    return roof.with_covered(sheet)  # у дома из частей — зоны под кровлей нижней части (gf#412)


def _mesh_input(out: Path, spec: HouseSpec, cfg: Config) -> tuple[Plan, HouseSpec]:
    """SVG нужен смотрелке. Длины и порядок стен для UV берём прямо с меша."""
    plan, eaves = mesh3d.mesh_to_plan(out / INPUT_OBJ)
    if eaves <= spec.plinth_m:
        raise PlanError("карниз меша не выше цоколя")
    floors = mesh3d.floor_count(eaves - spec.plinth_m, spec.floor_heights_m[0])
    heights = [(eaves - spec.plinth_m) / floors] * floors
    (out / INPUT_PLAN).write_text(plan_svg(plan, cfg))
    return plan, spec.model_copy(update={"floors": floors, "eaves_m": eaves,
                                        "floor_heights_m": heights})


def _step1_from_photo(photo_bytes: bytes, prompt: str, cfg: Config) -> Step1Response:
    """Шаг 1 напрямую по стартовому фото-референсу (через GPU-туннель или локально)."""
    try:
        if session := bridge.current.get():
            payload = session.request("/reference", prompt=prompt, state=None,
                                      photo=base64.b64encode(photo_bytes).decode())
            return Step1Response.model_validate(payload["answer"])
        response, _ = step1_reference.reference_predictor_from_env().predict(
            photo_bytes, prompt, None, cfg
        )
        return response
    except OSError as exc:
        raise ModelError(Refusal.INVALID_REQUEST, str(exc)) from exc


def _step1_response(req: PlanRun, cfg: Config,
                    ref_photo: tuple[bytes, str] | None) -> Step1Response | None:
    """Ответ шага 1 в режиме создания: по фото-референсу либо через QLoRA по тексту."""
    guarded = edit.guard_prompt(req.text)
    if guarded and "prompt_injection" in guarded.unsupported:
        raise ModelError(Refusal.INVALID_REQUEST, guarded.reply)
    if ref_photo is not None:
        response: Step1Response | None = _step1_from_photo(ref_photo[0], req.text, cfg)
    else:
        predictor = step1_lora.predictor_from_env()
        if native_edit.enabled() and req.text.strip():
            response = predictor.infer_only(req.text, None)
            if response.unsupported or response.patch.is_empty():
                raise ModelError(Refusal.INVALID_REQUEST, "Нужно уточнить описание дома.")
        else:
            active = predictor.has_adapter() and req.text.strip()
            response = predictor.predict(req.text, None, cfg) if active else None
    if response and "prompt_injection" in response.unsupported:
        raise ModelError(Refusal.INVALID_REQUEST, "Запрос отклонён.")
    return response


def _prepare(
    req: PlanRun, svg: str | Path, out: Path, cfg: Config, done: list[int], *,
    ref_photo: tuple[bytes, str] | None = None,
) -> tuple[FacadeSheet, Step1Response | None]:
    """Модель отвечает в режиме создания, до развёртки и раскладки."""
    response = _step1_response(req, cfg, ref_photo)
    spec = stub.spec_model("" if (native_edit.enabled() or ref_photo is not None) else req.text,
                           cfg.models.spec)
    if response:
        # Направление дормеров и сторона террасы требуют плана. Остальное известно сразу.
        patch = response.patch.model_copy(update={"dormers": None, "porch_roof": None})
        spec = _patched_spec(spec, patch, [], cfg)
    plan = None
    if isinstance(svg, Path):
        plan, spec = _mesh_input(out, spec, cfg)
    _write_spec(out, spec, cfg)
    done.append(1)
    if plan is None:
        plan = preprocess(svg, req.mode, cfg.plan)
    if response and (response.patch.dormers is not None or response.patch.porch_roof):
        extras = Step1Patch(dormers=response.patch.dormers, porch_roof=response.patch.porch_roof)
        spec = _patched_spec(spec, extras, [SideFacade(side=s) for s in plan.sides], cfg)
        _write_spec(out, spec, cfg)
    _write(out, 2, plan, plan_svg(plan, cfg))
    done.append(2)
    rule = cfg.plan.parts
    if isinstance(svg, Path):
        # У меша один измеренный карниз для всех крыльев.
        rule = rule.model_copy(update={"drop_floors": 0})
    bare = dormers.on_eaves(walls(spec, plan, rule))
    _write(out, 3, bare, sheet_svg(bare, cfg, annotations=False))
    done.append(3)
    return bare, response


def _patched_spec(spec: HouseSpec, patch: Step1Patch, sides: list[SideFacade],
                  cfg: Config) -> HouseSpec:
    empty = FacadeSheet(spec=spec, facades=sides)
    try:
        return edit.apply_edit(empty, Step1Response(patch=patch), cfg).sheet.spec
    except ValueError as exc:
        raise ModelError(Refusal.MODEL_NO_ANSWER, str(exc)) from exc


def _layout_response(checked: Checked, response: Step1Response | None, cfg: Config) -> Checked:
    """Операции с проёмами требуют элементов шага 4 и проходят обычный шаг 5."""
    if response is None:
        return checked
    patch = response.patch
    openings = Step1Patch(window_grid=patch.window_grid, shutters=patch.shutters,
                          casing=patch.casing, canopy=patch.canopy)
    if openings.is_empty() and not response.wall_ops:
        return checked
    operations = Step1Response(patch=openings, wall_ops=response.wall_ops)
    # Участки уже привязаны к собственным отметкам до сборки в _layout_parts.
    stepped = parts.stepped(checked.sheet)
    raw = edit.apply_edit(checked.sheet if stepped else checked.raw, operations, cfg).sheet
    result = (Checked(raw, raw, validate(raw, cfg.checks), checked.layout)
              if stepped else _check(raw, cfg, checked.layout))
    if bad := errors(result.violations):
        raise ModelError(Refusal.MODEL_NO_ANSWER, _rejected(bad))
    return result


def _write_spec(out: Path, spec: HouseSpec, cfg: Config) -> None:
    colors = {m.id: m.color or cfg.library.kinds.get(m.kind) for m in spec.materials}
    revisions.write_json(out / SPEC, {"spec": spec.model_dump(), "colors": colors})
    (out / SPEC_SVG).write_text(spec_svg(spec, cfg))


def _write_sheet(sheet: FacadeSheet, out: Path, cfg: Config, svg: str) -> dict:
    (out / SHEET).write_text(svg)
    (out / SHEET_JSON).write_text(sheet.model_dump_json(indent=2))
    has_png = to_png(out / SHEET, out / PREVIEW, cfg.sheet.preview.width_px)
    return {"sheet_json": SHEET_JSON, "preview": PREVIEW if has_png else None}


def finish(sheet: FacadeSheet, out: Path, cfg: Config, extra: dict) -> Path:
    """Шаг 6 и meta.json, в том числе для просмотра примера датасета."""
    return write_meta(out, cfg, {**_write_sheet(sheet, out, cfg, sheet_svg(sheet, cfg)), **extra})


def save_revision(folder: Path, sheet: FacadeSheet, cfg: Config,
                  change: dict | int) -> tuple[str, dict]:
    """Под внешней блокировкой добавить правку или восстановить номер из истории."""
    meta = json.loads((folder / META).read_text())
    svg = sheet_svg(sheet, cfg)
    with revisions.staging(folder, {Path(PREVIEW), revisions.LEGACY_FIRST}) as stage:
        history = revisions.advance(folder, stage, folder / SHEET_JSON, change)
        _write_spec(stage, sheet.spec, cfg)
        meta.update(_write_sheet(sheet, stage, cfg, svg))
        if meta.get("input_obj") == INPUT_OBJ:
            export_obj(sheet, cfg, stage / OBJ_DIR, folder / INPUT_OBJ)
        meta.update(_validation(stage, validate(sheet, cfg.checks)))
        meta.update(_identity(history))
        revisions.write_json(stage / META, meta)
        revisions.record(stage, history, stage / SHEET_JSON)
    return svg, history


def read_sheet(folder: Path) -> FacadeSheet | None:
    """Самостоятельное чтение пары meta.json и sheet.json."""
    with revisions.locked(folder, shared=True):
        return read_sheet_locked(folder)


def read_sheet_locked(folder: Path) -> FacadeSheet | None:
    """Владелец блокировки уже есть. Отказ до шага 6 не имеет листа."""
    meta = json.loads((folder / META).read_text())
    if not meta.get("sheet_json"):
        return None
    return FacadeSheet.model_validate_json((folder / meta["sheet_json"]).read_text())


def write_meta(out: Path, cfg: Config, extra: dict) -> Path:
    """meta.json прогона; extra заменяет общие поля и называет шаги («steps»): их пишет тот, кто
    знает, что записал (`_steps`, datasets/preview.py), а не наличие файлов в папке."""
    meta = {
        "date": datetime.now().isoformat(timespec="seconds"),
        "git_sha": git_sha(), "genfacade": version("genfacade"),
        "sheet_json": None, "preview": None,
        **extra,
        # Итоговые настройки целиком: прогон повторяется без исходной папки конфига.
        "config": cfg.model_dump(mode="json"),
    }
    revisions.write_json(out / META, meta)
    return out


def _steps(done: list[int]) -> list[dict]:
    """Шаги схемы для meta.json: у незаписанного — без файлов."""
    return [(s if s.n in done else Step(s.n, s.title, None))._asdict() for s in STEPS]
