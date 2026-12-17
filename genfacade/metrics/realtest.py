"""Таблица метрик против реального теста (gf#180, gf#210): эталон — дома ручной разметки, строки —
модель шага 4 (шаги 4–5 конвейера: страж, до attempts попыток; брак — {"error": …}), правило
GenPlan, синтетика val, подмены; калибровка «реальные против реальных» — половина домов против
другой. На машине с torch-fidelity в строках есть FID и KID (`genfacade realtest`, gpu.yml).

    <out>/<режим>/<строка>/<дом>.json   листы
    <out>/<режим>/rows/metrics.json     строки против всех реальных домов
    <out>/<режим>/half/metrics.json     подмены из одной половины реальных и сама она — против
                                        другой половины
    <out>/<режим>/slices/<имя>/metrics.json  то же против домов среза (`[realtest] slices`)
    <out>/summary.md                    сводка: строки обоих режимов, годных листов и колонки
                                        `[realtest] summary` (config/metrics.toml)

Строки моделей (gf#212, сравнение при переобучении — tools/retrain.sh): без `Rows` — модель
config/models.toml, строка `model`; с ними — `model-<имя>` на каждый чекпойнт (ответы — в этом
прогоне) и на каждую папку прошлого прогона (её листы `<режим>/model`): модель другой записи
токенов отвечает только на своём коде, а таблицу обе строки получают одну, этим кодом.
"""

import json
import shutil
import time
from pathlib import Path
from typing import NamedTuple

import numpy

from genfacade import baselines, pipeline, vectorizer
from genfacade.baselines import Baseline
from genfacade.config import Config
from genfacade.datasets import manual
from genfacade.metrics import calibrate, prompt, table
from genfacade.models.stub import ModelError
from genfacade.schema import (
    CalibrationRow,
    FacadeSheet,
    FixedField,
    Mode,
    Refusal,
    Source,
    Split,
)
from genfacade.snap import PLAN_CLASS, snap
from genfacade.train import tokens
from genfacade.train.tokens import Answer, TokenError, bare, given_sides

HALVES = ("half-a", "half-b")
REFUSED = "refusal"  # ключ ответа-отказа модели в <дом>.json строки модели: Refused.record()
SUBSTITUTES = (CalibrationRow.RANDOM, CalibrationRow.FOREIGN, CalibrationRow.EMPTY)
MODEL = "model"
VECTORIZER = "vectorizer"  # строки готового векторизатора: vectorizer-<имя>
SNAP = "snap"  # строка того же внешнего baseline после общего Шага 5: vectorizer-<имя>-snap
SUMMARY = "summary.md"
SLICES = "slices"   # <режим>/slices/<имя среза>/ — листы и metrics.json домов среза (gf#328)
REAL_HALF = "real-half"
GOOD = "годных"    # колонка: листов с разобранным SVG из всех домов, «k/n»


class Rows(NamedTuple):
    """Строки моделей: имя → чекпойнт и имя → папка прошлого `genfacade realtest`; строки
    векторизатора (gf#17): имя → папка `genfacade vectorize`."""

    models: dict[str, Path]
    sheets: dict[str, Path]
    vectorized: dict[str, Path] = {}


def run(cfg: Config, out: Path, synthetic: int, rows: Rows, *, fast: bool = False) -> Path:
    """Листы строк в каждом режиме и таблицы по ним; synthetic — домов синтетики val, 0 — все.
    Модели и папки строк проверяются до долгой работы: чужой словарь — отказ сразу.
    fast — без контрольных строк (genplan, generator, подмены и real-half), только модели и
    срезы против эталона (gf#508)."""
    layouts, sheets = _layouts(cfg, rows.models), _sheets(rows.sheets)
    real = calibrate.houses(Source.MANUAL, Split.TEST, 0, cfg)
    synth = {} if fast else calibrate.houses(Source.SYNTHETIC, Split.VAL, synthetic, cfg)
    prompts = _prompts(real, synth, cfg)
    for mode in Mode:
        given = {name: given_sides(sheet, mode) for name, sheet in real.items()}
        models = [answers(given, mode, run_cfg, out / mode / name)
                  for name, run_cfg in layouts.items()]
        models += [_copied(source / mode / MODEL, out / mode / name)
                   for name, source in sheets.items()]
        if fast:
            calibrate.write(out / mode / calibrate.REFERENCE, list(given), list(given.values()))
            folders, substitutes = [], []
        else:
            folders, substitutes = _folders(given, synth, mode, cfg, out / mode)
        traced = _vectorized(given, mode, rows.vectorized, out / mode, cfg)
        paired = models + folders[:1] + traced
        report = table.run(models + folders + traced, out / mode / calibrate.REFERENCE, cfg,
                           out / mode / "rows", prompts, paired=set(paired), expected_ids=set(real))
        if len(paired) >= 2:
            common = _common_valid(report, paired, set(real))
            _slice(paired, out / mode, "common-valid", common, cfg, prompts)
        if not fast:
            table.run([*substitutes, *_in_half(traced), out / mode / HALVES[0]],
                      out / mode / HALVES[1], cfg, out / mode / "half", prompts)
        _slices(models + folders[:1], out / mode, cfg, prompts)
        _same_houses(paired, traced, out / mode, cfg, prompts)
    (out / SUMMARY).write_text(summary(out, cfg))
    return out


def _prompts(real: dict[str, FacadeSheet], synth: dict[str, FacadeSheet],
             cfg: Config) -> dict[str, str]:
    """Шаг 4 получает HouseSpec на входе. Проверяем только утверждения о раскладке."""
    catalog = prompt.load_prompts(cfg)
    texts = {}
    for name in synth | real:
        text = catalog.get(name, {}).get("text", "")
        clauses = [c.clause for c in prompt.parse_claims(text, cfg.models.spec)
                   if c.kind in (prompt.ClaimKind.WINDOW_COUNT, prompt.ClaimKind.WINDOWS_BY_DOOR)
                   or (c.kind is prompt.ClaimKind.TRIM and c.expected[0] in prompt.TRIM_ELEMENT)]
        if clauses:
            texts[name] = ", ".join(clauses)
    return texts


def _common_valid(report: Path, paired: list[Path], shared: set[str]) -> set[str]:
    data = json.loads(report.read_text())
    rows = data["rows"]
    shared.difference_update(data["invalid_reference_ids"])
    for folder in paired:
        shared.difference_update(rows[str(folder)]["details"]["invalid_ids"])
    return shared


def _vectorized(
    given: dict, mode: Mode, sources: dict[str, Path], out: Path, cfg: Config
) -> list[Path]:
    """SDXL видит только текст. ControlNet и рендеры эталона видят проёмы плана."""
    modes = {"sdxl": Mode.BLIND, "cnet": Mode.WITH_OPENINGS}
    rows: list[Path] = []
    for name, source in sources.items():
        if modes.get(name, Mode.WITH_OPENINGS) is not mode:
            continue
        raw = vectorizer.write_row(given, source, out / f"{VECTORIZER}-{name}")
        rows.append(raw)
        rows.append(_snapped_row(given, raw, out / f"{VECTORIZER}-{name}-{SNAP}", cfg))
    return rows


def _snapped_row(given: dict, raw: Path, out: Path, cfg: Config) -> Path:
    """Копия сырой строки, пропущенная через общий Шаг 5: элементы в пределах
    `window_jump_m` от проёма плана становятся заданными планом и привязываются к нему."""
    names = [n for n in given if (raw / f"{n}.json").exists()]
    sheets = [FacadeSheet.model_validate_json((raw / f"{n}.json").read_text()) for n in names]
    calibrate.write(out, names, [_snap_baseline(sheet, cfg) for sheet in sheets])
    return out


def _snap_baseline(sheet: FacadeSheet, cfg: Config) -> FacadeSheet:
    """Лист внешнего baseline → Шаг 5: ближние к проёмам плана элементы помечаем заданными."""
    facades = []
    for f in sheet.facades:
        elements = list(f.elements)
        used: set[int] = set()
        for o in f.side.openings:
            cls = PLAN_CLASS[o.kind]
            best, best_d = None, None
            for i, e in enumerate(elements):
                if i in used or e.floor != 1 or e.cls is not cls or FixedField.X in e.fixed:
                    continue
                dist = abs(e.x_m - o.x_m)
                if dist <= cfg.checks.window_jump_m and (best_d is None or dist < best_d):
                    best, best_d = i, dist
            if best is not None:
                used.add(best)
                elements[best] = elements[best].model_copy(
                    update={"fixed": [FixedField.X, FixedField.W]})
        facades.append(f.model_copy(update={"elements": elements}))
    return snap(sheet.model_copy(update={"facades": facades}), cfg.checks)


def _in_half(rows: list[Path]) -> list[Path]:
    """Строки векторизатора — копии домов эталона, и против эталона, где эти дома есть, они
    выглядят лучше, чем есть (как подмена против своих домов, gf#268): их дома первой половины —
    против второй. Папка `<строка>@half-a`."""
    out = []
    for row in rows:
        folder = row.parent / f"{row.name}@{HALVES[0]}"
        folder.mkdir(exist_ok=True)
        for sheet in (row.parent / HALVES[0]).glob("*.json"):
            if (row / sheet.name).exists():
                shutil.copy(row / sheet.name, folder / sheet.name)
        out.append(folder)
    return out


def _layouts(cfg: Config, models: dict[str, Path]) -> dict[str, Config]:
    """Строка → настройки с её чекпойнтом. Без `--model` — модель config/models.toml, если
    она есть; с ними — каждая, и её словарь — нынешней записи токенов."""
    if not models:
        found = pipeline.trained_model(cfg.models.layout) is not None
        return {MODEL: cfg} if found else {}
    out = {}
    for name, path in models.items():
        settings = cfg.models.layout.model_copy(update={"checkpoint": path})
        model = pipeline.trained_model(settings)
        if model is None:
            raise ModelError(Refusal.MODEL_MISSING, f"нет чекпойнта {path}")
        current = tokens.vocabulary(cfg)
        if model.words != current and not tokens.legacy_vocabulary(model.words, current):
            raise ModelError(Refusal.MODEL_MISMATCH,
                             f"словарь {path} не совпадает с нынешней записью токенов: листы "
                             "этой модели — её кодом, сюда — папкой прошлого прогона")
        models_cfg = cfg.models.model_copy(update={"layout": settings})
        out[f"{MODEL}-{name}"] = cfg.model_copy(update={"models": models_cfg})
    return out


def _sheets(folders: dict[str, Path]) -> dict[str, Path]:
    """Строка → папка прошлого прогона, в которой есть листы модели в обоих режимах."""
    for folder in folders.values():
        for mode in Mode:
            if not (folder / mode / MODEL).is_dir():
                raise FileNotFoundError(f"нет листов модели {folder / mode / MODEL}")
    return {f"{MODEL}-{name}": folder for name, folder in folders.items()}


def _copied(source: Path, out: Path) -> Path:
    """Листы прошлого прогона — копией: папка запуска полна сама по себе."""
    shutil.copytree(source, out, dirs_exist_ok=True)
    return out


def _folders(given: dict, synth: dict, mode: Mode, cfg: Config,
             out: Path) -> tuple[list[Path], list[Path]]:
    """Эталон, половины, синтетика, правило GenPlan и подмены — строки без модели; given —
    реальные дома с условием режима. Вернуть строки против всех реальных домов и подмены —
    они из первой половины домов и идут против второй, как «реальные против реальных»: подмена
    копирует у настоящего дома всё, кроме места окон, и против своих же домов находила у каждой
    стены близнеца (c2st random по доле остекления 0,082, gf#268)."""
    names, sheets = list(given), list(given.values())
    rng = numpy.random.default_rng(cfg.metrics.seed)
    calibrate.write(out / calibrate.REFERENCE, names, sheets)
    first = set(rng.permutation(names)[: len(names) // 2])
    halves = []
    for part, keep in zip(HALVES, (True, False), strict=True):
        pick = [(n, s) for n, s in zip(names, sheets, strict=True) if (n in first) == keep]
        calibrate.write(out / part, [n for n, _ in pick], [s for _, s in pick])
        halves.append(pick)
    calibrate.write(out / CalibrationRow.GENERATOR, list(synth),
                    [given_sides(s, mode) for s in synth.values()])
    baselines.run(Baseline.GENPLAN, out / calibrate.REFERENCE, cfg, out / "genplan")
    own = [n for n, _ in halves[0]]
    for name in SUBSTITUTES:
        calibrate.write(out / name, own, calibrate.ROWS[name]([s for _, s in halves[0]], rng))
    return [out / "genplan", out / CalibrationRow.GENERATOR], [out / n for n in SUBSTITUTES]


def _slices(rows: list[Path], out: Path, cfg: Config, prompts: dict[str, str]) -> None:
    """Срезы домов (`[realtest] slices`): листы строк и эталона — только домов среза, таблица —
    `slices/<имя>/metrics.json`; строки синтетики и подмен — не по домам, в срез не входят."""
    for name, source in cfg.metrics.realtest.slices.items():
        _slice(rows, out, name, manual.ids(source, cfg.data.manual), cfg, prompts)


def _same_houses(rows: list[Path], traced: list[Path], out: Path, cfg: Config,
                 prompts: dict[str, str]) -> None:
    """Векторизатор мог успеть не все дома: остальные строки — против тех же домов, срез
    `<строка векторизатора>-houses`; синтетика и подмены — не по домам, в него не входят."""
    for row in traced:
        houses = {p.stem for p in row.glob("*.json")}
        if houses != {p.stem for p in (out / calibrate.REFERENCE).glob("*.json")}:
            _slice(rows, out, f"{row.name}-houses", houses, cfg, prompts)


def _slice(rows: list[Path], out: Path, name: str, houses: set[str], cfg: Config,
           prompts: dict[str, str]) -> None:
    folder = out / SLICES / name
    for row in [*rows, out / calibrate.REFERENCE]:
        for sheet in (s for s in row.glob("*.json") if s.stem in houses):
            (folder / row.name).mkdir(parents=True, exist_ok=True)
            shutil.copy(sheet, folder / row.name / sheet.name)
    if (folder / calibrate.REFERENCE).is_dir() or name == "common-valid":
        paths = [folder / r.name for r in rows]
        ids = houses & {p.stem for p in (out / calibrate.REFERENCE).glob("*.json")}
        table.run(paths, folder / calibrate.REFERENCE, cfg, folder, prompts,
                  paired=set(paths), expected_ids=ids)


def named_rows(out: Path, mode: Mode) -> list[tuple[str, dict]]:
    """Строки таблицы режима из metrics.json (а не из summary.md): (имя строки, её метрики);
    подмены и реальные против реальных — из таблицы половин, реальные — последней, под именем
    real-half."""
    def read(part: str) -> list[tuple[str, dict]]:
        rows = json.loads((out / mode / part / table.METRICS).read_text())["rows"]
        return [(Path(k).name, r) for k, r in rows.items()]

    half = ([(REAL_HALF if n == HALVES[0] else n, r) for n, r in read("half")]
            if (out / mode / "half" / table.METRICS).is_file() else [])
    sliced = [(f"{n}@{s.name}", r) for s in sorted((out / mode / SLICES).glob("*"))
              for n, r in read(f"{SLICES}/{s.name}")]
    return read("rows") + sliced + half


def summary(out: Path, cfg: Config) -> str:
    """Сводка Markdown: строка таблицы на (строку, режим), реальные против реальных — последней
    в режиме; годных листов — из доли valid и числа домов."""
    columns = cfg.metrics.realtest.summary
    lines = [f"| строка | режим | {GOOD} | " + " | ".join(columns) + " |",
             "|---|---|---|" + "---|" * len(columns)]
    for mode in Mode:
        lines += [f"| {name} | {mode} | {good(r)} | " + " | ".join(str(r[c]) for c in columns)
                  + " |" for name, r in named_rows(out, mode)]
    return "\n".join(lines) + "\n"


def good_count(row: dict) -> int:
    return round((row["valid"] or 0) * row["count"])


def good(row: dict) -> str:
    return f"{good_count(row)}/{row['count']}"


class _Measured:
    """Считаем вызовы на границе модели, включая уже готовые части при отказе следующей.

    Слова — длина возвращённой последовательности, включая контекст в ответе redo.
    Вызов answers с пачкой считается один раз. Внешние запросы поставщика не измеряются.
    """

    def __init__(self, model):
        self.model = model
        self.path, self.prompt = model.path, model.prompt
        self.batches = 0
        self.retries = 0
        self.raw: list[Answer | TokenError] = []

    def answers(self, *args):
        self.batches += 1
        batch = self.model.answers(*args)
        self.raw.extend(batch)
        return batch

    def redo(self, *args):
        self.retries += 1
        try:
            answer = self.model.redo(*args)
        except TokenError as exc:
            self.raw.append(exc)
            raise
        self.raw.append(answer)
        return answer

    def report(self, elapsed: float, attempts: list[dict]) -> dict:
        return {"elapsed_s": elapsed, "calls": self.batches + self.retries,
                "batches": self.batches, "wall_retries": self.retries,
                "tokens": sum(len(a.words) for a in self.raw), "attempts": attempts,
                "raw": [None if isinstance(a, TokenError) else a.sheet.model_dump(mode="json")
                        for a in self.raw]}


def answers(given: dict[str, FacadeSheet], mode: Mode, cfg: Config, out: Path,
            model=None) -> Path:
    """Ответ модели на каждый дом: лист после шагов 4–5 или {"refusal": …, "attempts": …} — брак
    после попыток; у неразобранной попытки — её слова (датчик обрыва gf#257). model — не
    чекпойнт cfg, а своя модель того же интерфейса (LLM базового подхода, `genfacade/llm.py`)."""
    out.mkdir(parents=True, exist_ok=True)
    measure = cfg.models.layout.measure_layout
    if measure and model is None:
        model = pipeline.trained_model(cfg.models.layout)
    reports = {}
    for name, sheet in given.items():
        meter = _Measured(model) if measure and model is not None else None
        req = pipeline.PlanRun(plan=name, text="", mode=mode)
        walls = bare(sheet)
        start = time.perf_counter()
        try:
            got = pipeline.layout(walls, req, cfg, meter or model)
            elapsed = time.perf_counter() - start
            attempts = got.layout["attempts"] if meter else []
            text = got.sheet.model_dump_json()
        except ModelError as e:
            elapsed = time.perf_counter() - start
            attempts = e.attempts
            text = json.dumps({REFUSED: e.record(), "attempts": attempts}, ensure_ascii=False)
        if meter is not None:
            reports[name] = meter.report(elapsed, attempts)
        (out / f"{name}.json").write_text(text)
    if reports:
        target = out.parent / f"{out.name}.measure.json"
        target.write_text(json.dumps(reports, ensure_ascii=False))
    return out
