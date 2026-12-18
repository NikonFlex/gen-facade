"""Шаг 4, gf#162. Одинаковое условие и первый годный ответ каждой части дома.

Журнал хранит даже отброшенные попытки. Папки model/ читаются командой realtest --sheets.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from statistics import mean
from time import perf_counter

from pydantic import ValidationError

from genfacade import llm, parts, pipeline
from genfacade.config import Config
from genfacade.metrics import bootstrap, calibrate, measures, realtest, table
from genfacade.models.stub import ModelError
from genfacade.schema import FacadeSheet, Mode, Refusal, Refused, Source, Split
from genfacade.train import tokens
from genfacade.validate import errors, validate
from tools import frontier_json

Call = Callable[[str, str, str], str]


class Control(StrEnum):
    GUARD = "gpt-guard"
    FREE = "gpt-free"


@dataclass
class _Client:
    provider: str
    call: Call
    prefix: str
    index: int = 0

    def complete(self, prompt: str) -> str:
        self.index += 1
        try:
            return self.call(self.provider, f"{self.prefix}-{self.index}", prompt)
        except RuntimeError as exc:
            # Транспортный отказ не даёт модели дополнительных попыток генерации.
            raise ModelError(Refusal.LLM_UNAVAILABLE, str(exc)) from exc


@dataclass
class _External(llm.LlmLayout):
    path: Path
    api: llm.Client
    pool: llm.Pool

    json_layout: bool

    def prompt(self, house: FacadeSheet, mode: Mode, cfg: Config) -> str:
        try:
            return frontier_json.prompt(house, mode, cfg, self.pool, json_layout=self.json_layout)
        except tokens.TokenError as exc:
            raise ModelError(Refusal.HOUSE_OUT_OF_MODEL, str(exc)) from exc

    def _tried(self, text: str, house: FacadeSheet, cfg: Config):
        if self.json_layout:
            try:
                text = llm.record(frontier_json.words(text))
            except tokens.TokenError as exc:
                return exc
        words = llm.reply_words(text)
        unknown = set(words).difference(tokens.vocabulary(cfg))
        if unknown:
            return tokens.TokenError(f"Вне словаря: {min(unknown)!r}", words)
        # У локальной модели маркер уже в префиксе.
        if words and words[0] != tokens.Mark.ANSWER:
            text = f"{tokens.Mark.ANSWER} {text}"
        return super()._tried(text, house, cfg)


def external(provider: str, call: Call, pool: llm.Pool, prefix: str, *,
             json_layout: bool = False) -> llm.LlmLayout:
    """Новый экземпляр на один дом, ключи различают повторы и части."""
    return _External(Path(provider), _Client(provider, call, prefix), pool, json_layout)


def _houses(cfg: Config, limit: int, buildingnet: bool):
    sources = [Source.MANUAL, Source.BUILDINGNET] if buildingnet else [Source.MANUAL]
    rows = {src: calibrate.houses(src, Split.TEST, limit, cfg) for src in sources}
    for src, houses in rows.items():
        if not houses:
            raise ValueError(f"Нет домов {src}/{Split.TEST}")
    return rows


def counts(cfg: Config, limit: int, buildingnet: bool = False) -> dict[str, dict[str, int]]:
    """Верхняя граница первичных вызовов для одного поставщика и одного режима."""
    return {src.value: {name: len(llm.units(tokens.bare(sheet))) for name, sheet in houses.items()}
            for src, houses in _houses(cfg, limit, buildingnet).items()}


def local_model(cfg: Config):
    model = pipeline.trained_model(cfg.models.layout)
    if model is None:
        raise ModelError(Refusal.MODEL_MISSING, str(cfg.models.layout.checkpoint))
    if model.words != tokens.vocabulary(cfg):
        raise ModelError(Refusal.MODEL_MISMATCH, "Нужны веса для полного условия шага 4")
    return model


def _issues(sheet, cfg):
    return [v.rule for v in errors(validate(sheet, cfg.checks))]


class _Observed:
    """Снимает результаты до отбраковки, выбор и сборку выполняет pipeline.layout."""

    def __init__(self, model):
        self.model, self.path = model, model.path
        self.log: list[dict] = []
        self.first: list[FacadeSheet] = []
        self.part = 0

    def prompt(self, sheet, mode, cfg):
        self.part += 1
        return self.model.prompt(sheet, mode, cfg)

    def answers(self, prompt, sheet, seed, cfg, n):
        trial = {"part": self.part, "round": seed - cfg.models.layout.seed + 1, "seed": seed}
        self.log.append(trial)
        start = perf_counter()
        try:
            [answer] = self.model.answers(prompt, sheet, seed, cfg, n)
        except ValidationError as exc:
            answer = tokens.TokenError(str(exc).splitlines()[0])
        except ModelError as exc:
            trial["refusal"] = exc.record()
            raise
        finally:
            trial["seconds"] = perf_counter() - start
        trial["words"] = answer.words
        if isinstance(answer, tokens.TokenError):
            trial["decode_error"] = str(answer)
        else:
            if trial["round"] == 1:
                self.first.append(answer.sheet)
            checked = pipeline._check(answer.sheet, cfg, {})
            trial.update(raw=answer.sheet.model_dump(mode="json"),
                         snapped=checked.sheet.model_dump(mode="json"),
                         raw_errors=_issues(answer.sheet, cfg),
                         errors=[v.rule for v in errors(checked.violations)])
        return [answer]

    def first_raw(self, bare: FacadeSheet) -> FacadeSheet | None:
        if not parts.stepped(bare):
            return self.first[0] if self.first else None
        subs = parts.sub_sheets(bare)
        if len(self.first) != len(subs):
            return None
        return parts.merge(bare, dict(zip(subs, self.first, strict=True)),
                           {n: items for n, (_, items) in subs.items()})


def _evaluate(bare, req, cfg, observer):
    result = {"valid": False}
    try:
        checked = pipeline.layout(bare, req, cfg, observer)
        if bad := errors(checked.violations):
            raise ModelError(Refusal.MODEL_NO_ANSWER, pipeline._rejected(bad))
        sheet = checked.sheet
        result.update(valid=True, windows=sum(len(measures.windows(f)) for f in sheet.facades),
                      walls=len(sheet.facades))
        text = sheet.model_dump_json()
    except Refused as exc:
        result["refusal"] = exc.record()
        text = json.dumps({realtest.REFUSED: exc.record()}, ensure_ascii=False)
    first = observer.first_raw(bare)
    result["parsed@1"] = first is not None
    result["raw_valid@1"] = first is not None and not _issues(first, cfg)
    result["attempts"] = len(observer.log)
    result["rounds"] = max((trial["round"] for trial in observer.log), default=0)
    for k in range(1, cfg.models.layout.attempts + 1):
        result[f"valid@{k}"] = result["valid"] and result["rounds"] <= k
    return result, text


def _summarize(houses, cfg):
    n = len(houses)
    keys = ["parsed@1", "raw_valid@1", "valid",
            *(f"valid@{k}" for k in range(1, cfg.models.layout.attempts + 1))]
    rates = {k: sum(h[k] for h in houses.values()) / n for k in keys}
    ok = [h for h in houses.values() if h["valid"]]
    rates["windows_per_wall"] = (sum(h["windows"] for h in ok) / sum(h["walls"] for h in ok)
                                 if ok else None)
    rates["empty_houses"] = sum(h["windows"] == 0 for h in ok)
    return {**rates, "n": n, "houses": houses}


def _paired(rows, cfg):
    baseline = rows[Control.GUARD]["houses"]
    weights = bootstrap.weights(len(baseline), cfg)
    for row in rows.values():
        houses = row["houses"]
        row["common_with_guard"] = [i for i in baseline if houses[i]["valid"]
                                    and baseline[i]["valid"]]
        for metric in ("valid", "valid@1"):
            delta = [houses[i][metric] - baseline[i][metric] for i in baseline]
            row[f"delta_{metric}"] = mean(delta)
            row[f"delta_{metric}_ci95"] = bootstrap.average(weights, delta)


@dataclass
class _Session:
    cfg: Config
    out: Path
    providers: list[str]
    call: Call
    local_model: object
    pool: llm.Pool
    json_layout: bool

    def row(self, houses, method, mode, *, json_layout=False):
        label = f"{method}-json" if json_layout else method
        layout = self.cfg.models.layout.model_copy(update={"constrain": method is Control.GUARD})
        cfg = self.cfg.model_copy(update={"models": self.cfg.models.model_copy(
            update={"layout": layout})})
        folder = self.out / label / mode
        for sub in (realtest.MODEL, "attempts"):
            (folder / sub).mkdir(parents=True, exist_ok=True)
        results = {}
        for name, sheet in houses.items():
            bare = tokens.bare(tokens.given_sides(sheet, mode))
            req = pipeline.PlanRun(plan=name, text="", mode=mode)
            key = f"layout-{self.out.parent.name}-{self.out.name}-{label}-{mode}-{name}"
            model = (self.local_model if isinstance(method, Control)
                     else external(method, self.call, self.pool, key, json_layout=json_layout))
            observer = _Observed(model)
            results[name], text = _evaluate(bare, req, cfg, observer)
            (folder / realtest.MODEL / f"{name}.json").write_text(text)
            (folder / "attempts" / f"{name}.json").write_text(
                json.dumps(observer.log, ensure_ascii=False))
        return _summarize(results, cfg)

    def rows(self, houses, mode):
        methods = [*Control, *self.providers] if self.local_model is not None else self.providers
        rows = {method: self.row(houses, method, mode) for method in methods}
        if self.json_layout:
            for provider in self.providers:
                rows[f"{provider}-json"] = self.row(houses, provider, mode, json_layout=True)
        if self.local_model is not None:
            _paired(rows, self.cfg)
        return rows


def run(cfg: Config, out: Path, providers: list[str], call: Call, limit: int, *,
        buildingnet: bool = False, repeats: int = 1, attempts: int = 3, local: bool = True,
        json_layout: bool = False) -> dict:
    """Отдельная строка на источник, режим, независимый повтор и модель."""
    if min(repeats, attempts) < 1 or limit < 0:
        raise ValueError("Неверный размер серии")
    names = [*providers, *(f"{p}-json" for p in providers if json_layout)]
    if len(set(names)) != len(names) or set(names).intersection(Control):
        raise ValueError("Имена строк сравнения должны различаться")
    model = local_model(cfg) if local else None
    data = _houses(cfg, limit, buildingnet)
    pool = llm.Pool.load(cfg) if providers else llm.Pool([])
    if providers and cfg.baselines.llm.shots and not pool.shots:
        raise ValueError("Нет синтетических примеров train")
    report = {src: {mode: {} for mode in Mode} for src in data}
    for repeat in range(repeats):
        layout = cfg.models.layout.model_copy(update={
            "attempts": attempts, "best_of": 1, "wall_retry": False,
            "seed": cfg.models.layout.seed + repeat * attempts})
        models = cfg.models.model_copy(update={"layout": layout})
        settings = cfg.model_copy(update={"models": models})
        for src, houses in data.items():
            session = _Session(settings, out / src / str(repeat), providers, call, model,
                               pool, json_layout)
            for mode in Mode:
                report[src][mode][str(repeat)] = session.rows(houses, mode)
    return report


def _scores(path):
    rows = json.loads(path.read_text())["rows"]
    return {Path(folder).name: values for folder, values in rows.items()}


def _pairs(path, report, cfg, prompts):
    """Если одна строка пуста, сравнение оставшихся с контролем всё равно определено."""
    root = path.parent.parent
    control = root / Control.GUARD
    result = {}
    if Control.GUARD not in report["rows"]:
        return result
    for name in report["rows"]:
        if name == Control.GUARD:
            continue
        rows = [control, root / name]
        shared = realtest._common_valid(path, rows, set(report["ids"]))
        if shared == set(report["common"]):
            scores = {m: report["common_rows"][m] for m in (Control.GUARD, name) if shared}
        elif len(shared) == len(report["ids"]):
            scores = {m: report["rows"][m] for m in (Control.GUARD, name)}
        else:
            label = f"pair-{name}"
            realtest._slice(rows, root, label, shared, cfg, prompts)
            scores = _scores(root / realtest.SLICES / label / table.METRICS)
        result[name] = {"common": sorted(shared), "rows": scores}
    return result


def _measure(cfg, root, samples, rows):
    mode = Mode(root.name)
    ids = list(next(iter(rows.values()))["houses"])
    truth = {key: samples[key] for key in ids}
    given = [tokens.given_sides(sheet, mode) for sheet in truth.values()]
    target = root / calibrate.REFERENCE
    calibrate.write(target, ids, given)
    prompts = realtest._prompts(truth, {}, cfg)
    folders = [realtest._copied(root.parent.parent / m / mode / realtest.MODEL, root / m)
               for m in rows]
    path = table.run(folders, target, cfg, root / "rows", prompts, paired=set(folders),
                     expected_ids=set(ids))
    shared = realtest._common_valid(path, folders, set(ids))
    common = root / realtest.SLICES / "common-valid"
    sliced = {}
    if shared:
        realtest._slice(folders, root, common.name, shared, cfg, prompts)
        sliced = _scores(common / table.METRICS)
    report = {"ids": ids, "rows": _scores(path), "common": sorted(shared), "common_rows": sliced}
    report["paired"] = _pairs(path, report, cfg, prompts)
    return report


def score(cfg: Config, out: Path, report: dict) -> dict:
    """Повторный расчёт по сохранённым листам без генерации и платных вызовов."""
    results = {}
    for src, modes in report.items():
        samples = calibrate.houses(Source(src), Split.TEST, 0, cfg)
        results[src] = {mode: {repeat: _measure(
            cfg, out / src / repeat / "realtest" / mode, samples, rows)
            for repeat, rows in runs.items()} for mode, runs in modes.items()}
    return results


def methods(out: Path, source: str, mode: str, repeat: str = "0") -> dict[str, Path]:
    """Папки пересечения для human_study.build_study, с обязательной строкой reference."""
    folder = out / source / repeat / "realtest" / mode / realtest.SLICES / "common-valid"
    path = folder / table.METRICS
    if not path.is_file():
        return {}
    return {name: folder / name for name in [*_scores(path), calibrate.REFERENCE]}
