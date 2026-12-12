"""Конвейер и его трасса: выход каждого шага — в папку прогона
(`generation: Конвейер из семи шагов`, `generation: Трасса шагов`).

`generate`: SVG-план GenPlan + текст → шаги 1–6, у каждого JSON и SVG. Смотрелка и CLI читают
одно и то же — папку прогона с `meta.json`, где перечислены шаги и файлы. Прогон, остановленный
отказом (план отклонён, модель не ответила), тоже пишет `meta.json`: шаги до отказа и причину.
"""

import json
import math
import re
import subprocess  # noqa: S404 — только git rev-parse
from collections import Counter
from collections.abc import Iterator
from datetime import datetime
from importlib.metadata import version
from itertools import islice
from pathlib import Path
from typing import NamedTuple

import numpy
from pydantic import BaseModel

from genfacade import dormers, entrance_gable, part_roofs, parts, roof
from genfacade.config import Config, LayoutModel, Parts
from genfacade.metrics import blind_density, realism
from genfacade.models import stub
from genfacade.models.stub import ModelError
from genfacade.plan.genplan_svg import PlanError
from genfacade.plan.preprocess import preprocess
from genfacade.render.plan_svg import plan_svg
from genfacade.render.preview import to_png
from genfacade.render.spec_svg import spec_svg
from genfacade.render.svg import sheet_svg
from genfacade.schema import (
    FacadeSheet,
    HouseScore,
    HouseSpec,
    Mode,
    Plan,
    Refusal,
    Rule,
    SideFacade,
    Violation,
)
from genfacade.snap import snap
from genfacade.train.tokens import TokenError
from genfacade.unfold import unfold
from genfacade.validate import errors, validate

SPEC, PLAN_SVG, UNFOLD, LAYOUT, SNAPPED, SHEET = (
    "01_spec.json", "02_plan.svg", "03_unfold.svg", "04_layout.svg", "05_snapped.svg",
    "06_sheet.svg")
SPEC_SVG, PLAN_JSON, UNFOLD_JSON, LAYOUT_JSON, SNAPPED_JSON, SHEET_JSON = (
    "01_spec.svg", "02_plan.json", "03_unfold.json", "04_layout.json", "05_snapped.json",
    "sheet.json")
REQUEST, INPUT_PLAN, VIOLATIONS, PREVIEW, META = (
    "request.json", "input_plan.svg", "violations.json", "preview.png", "meta.json")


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


def generate(req: PlanRun, svg: str, out: Path, cfg: Config) -> Path:
    """План GenPlan + текст → трасса шагов 1–6.

    Дефектный план — PlanError, вход, на который не ответит модель (стаб), — ModelError; трасса
    до отказа и meta.json с причиной («refusal») остаются в папке прогона.
    """
    out.mkdir(parents=True, exist_ok=True)
    for name in _trace_files():  # папка задана руками (-o): шаги прошлого прогона — не наши
        (out / name).unlink(missing_ok=True)
    (out / INPUT_PLAN).write_text(svg)
    (out / REQUEST).write_text(req.model_dump_json(indent=2))
    base = {"source": req.plan, "input": REQUEST, "plan_input": INPUT_PLAN,
            "request": req.model_dump()}
    done: list[int] = []  # шаги, которые прогон записал: их и только их называет meta.json
    try:
        raw, sheet, violations, trace = layout(_prepare(req, svg, out, cfg, done), req, cfg)
    except REFUSALS as e:
        write_meta(out, cfg, {**base, "steps": _steps(done), "refusal": e.record()})
        raise
    _write(out, 4, raw, sheet_svg(raw, cfg, violations=[], annotations=False))
    _write(out, 5, sheet, sheet_svg(sheet, cfg, violations=violations, annotations=False))
    (out / VIOLATIONS).write_text(json.dumps(
        [v.model_dump() for v in violations], ensure_ascii=False, indent=2))
    extra = {  # шаги 4–5 записаны выше, шаг 6 пишет finish
        **base, "steps": _steps([*done, 4, 5, 6]), "violations": VIOLATIONS, "layout": trace,
        "errors": len(errors(violations)), "warnings": len(violations) - len(errors(violations)),
    }
    return finish(sheet, out, cfg, extra)


def _trace_files() -> set[str]:
    """Все файлы, которые пишет прогон, кроме входа."""
    steps = {getattr(s, k) for s in STEPS for k in FILE_FIELDS}
    return steps | {VIOLATIONS, PREVIEW, META}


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


def layout(bare: FacadeSheet, req: PlanRun, cfg: Config, model=None) -> Checked:
    """Шаги 4–5. Обученная модель (config/models.toml), если чекпойнт есть, иначе стаб.
    Брак модели — ответ не разобран или ошибка валидатора — генерация заново с новым seed
    (`generation: Брак — заново`), с `wall_retry` — только бракованной стены; из best_of годных
    ответов берётся самый правдоподобный (gf#213). Стаб детерминирован, его не повторяем.
    model — своя модель того же интерфейса (`prompt`, `answers`, `path`): так на этих шагах
    отвечает LLM базового подхода (`genfacade/llm.py`), и ответ ей проверяют те же привязка и
    валидатор."""
    if parts.stepped(bare):
        return _layout_parts(bare, req, cfg, model)
    settings = cfg.models.layout
    label = str(settings.checkpoint) if model is None else str(model.path)
    model = trained_model(settings) if model is None else model
    if model is None:
        raw = stub.layout_all(bare, stub.LayoutContext(bare.spec, req.mode, req.text))
        return _check(raw, cfg, {"model": "stub", "attempts": []})
    trace = {"model": label, "attempts": []}
    good = list(islice(_good(model, model.prompt(bare, req.mode, cfg), bare, cfg, trace),
                       settings.best_of))
    if not good:
        raise ModelError(Refusal.MODEL_NO_ANSWER,
                         f"за {len(trace['attempts'])} попыток нет годного ответа; причины — "
                         f"{_reasons(trace['attempts'])}", trace["attempts"])
    return good[0] if len(good) == 1 else _likeliest(good, Path(req.plan).stem, cfg, req.mode)


def _layout_parts(bare: FacadeSheet, req: PlanRun, cfg: Config, model) -> Checked:
    """Шаги 4–5 для дома из частей разной высоты (gf#322): участки части одной этажности — «дом»
    для модели (она видит стены с параметрами своей части, как прямоугольный дом), ответы
    собираются на стены дома, привязка и валидатор — по сборке."""
    subs = parts.sub_sheets(bare)
    done = {floors: layout(sub, req, cfg, model) for floors, (sub, _) in subs.items()}
    items = {floors: pcs for floors, (_, pcs) in subs.items()}
    raw = parts.merge(bare, {n: c.raw for n, c in done.items()}, items)
    sheet = parts.merge(bare, {n: c.sheet for n, c in done.items()}, items)
    trace = {"model": next(iter(done.values())).layout["model"],
             "attempts": [a for c in done.values() for a in c.layout["attempts"]],
             "parts": {str(n): c.layout for n, c in done.items()}}
    return Checked(raw, sheet, validate(sheet, cfg.checks), trace)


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
    from genfacade.metrics import calibrate  # он через store импортирует этот модуль

    ref = cfg.models.layout.reference
    key = (cfg.data.paths.samples_dir.resolve(), ref.source, ref.split)
    if key not in _houses:
        houses = calibrate.houses(ref.source, ref.split, 0, cfg)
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


def _prepare(req: PlanRun, svg: str, out: Path, cfg: Config, done: list[int]) -> FacadeSheet:
    """Шаги 1–3: параметры дома, план, развёртка — с трассой; записанный шаг — в done.

    Шаг 1 — модель (пока стаб): текст → HouseSpec.
    """
    spec = stub.spec_model(req.text, cfg.models.spec)
    # цвета — для смотрелки: у палитры без цвета берётся цвет вида из библиотеки
    colors = {m.id: m.color or cfg.library.kinds.get(m.kind) for m in spec.materials}
    (out / SPEC).write_text(json.dumps({"spec": spec.model_dump(), "colors": colors},
                                       ensure_ascii=False, indent=2))
    (out / SPEC_SVG).write_text(spec_svg(spec, cfg))
    done.append(1)
    plan = preprocess(svg, req.mode, cfg.plan)
    _write(out, 2, plan, plan_svg(plan, cfg))
    done.append(2)
    bare = walls(spec, plan, cfg.plan.parts)
    bare = dormers.on_eaves(bare)  # дормеры стаба шага 1 — по скатам плана (gf#457)
    _write(out, 3, bare, sheet_svg(bare, cfg, annotations=False))
    done.append(3)
    return bare


def finish(sheet: FacadeSheet, out: Path, cfg: Config, extra: dict) -> Path:
    """Шаг 6 и meta.json: лист, JSON, PNG; extra — поля прогона, они же заменяют общие
    (у просмотра примера датасета шагов меньше — datasets/preview.py)."""
    (out / SHEET).write_text(sheet_svg(sheet, cfg))
    (out / SHEET_JSON).write_text(sheet.model_dump_json(indent=2))
    has_png = to_png(out / SHEET, out / PREVIEW, cfg.sheet.preview.width_px)
    return write_meta(out, cfg, {"sheet_json": SHEET_JSON,
                                 "preview": PREVIEW if has_png else None, **extra})


def read_sheet(folder: Path) -> FacadeSheet | None:
    """Лист прогона по sheet.json из meta.json; прогон до листа не дошёл — None."""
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
    (out / META).write_text(json.dumps(meta, ensure_ascii=False, indent=2))
    return out


def _steps(done: list[int]) -> list[dict]:
    """Шаги схемы для meta.json: у незаписанного — без файлов."""
    return [(s if s.n in done else Step(s.n, s.title, None))._asdict() for s in STEPS]


def git_sha() -> str | None:
    try:
        res = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True,  # noqa: S603, S607
                             text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    return res.stdout.strip()
