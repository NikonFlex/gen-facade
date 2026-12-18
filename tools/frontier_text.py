"""Шаг 1 сравнения. Проверяем ответ до починки JSON и после неё, без отката на правила."""

import json
from collections import Counter
from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import asdict, dataclass
from enum import StrEnum
from pathlib import Path
from time import perf_counter

from pydantic import ValidationError

from genfacade import edit
from genfacade.config import Config
from genfacade.datasets.synthetic import build
from genfacade.metrics import step1_eval
from genfacade.models import step1_lora
from genfacade.models.step1_schema import Step1Response
from genfacade.train.step1_records import CorpusRecord, ModeKind, read_jsonl

DATASETS = {"manual": Path("tests/fixtures/step1_manual.jsonl"),
            "test": Path("data/step1/test.jsonl")}
Call = Callable[[str, str, str], str]
Generate = Callable[[int], str]


class Control(StrEnum):
    LOCAL = "local"
    BASE = "base"
    RULE = "rule"


@dataclass(frozen=True)
class Attempt:
    raw: str
    raw_json: bool
    raw_schema: bool
    parsed: Step1Response | None
    failure: str | None
    ms: float

    def trace(self) -> dict:
        parsed = self.parsed.model_dump(mode="json") if self.parsed else None
        return {**vars(self), "parsed": parsed}


def _measure(generate: Generate, index: int) -> Attempt:
    start = perf_counter()
    try:
        raw = generate(index)
    except RuntimeError as err:
        return Attempt("", False, False, None, str(err), (perf_counter() - start) * 1000)
    ms = (perf_counter() - start) * 1000
    try:
        json.loads(raw)
        syntax = True
    except json.JSONDecodeError:
        syntax = False
    try:
        parsed = Step1Response.model_validate_json(raw)
        return Attempt(raw, syntax, True, parsed, None, ms)
    except ValidationError:
        return Attempt(raw, syntax, False, step1_lora._validated(raw), None, ms)


def _local() -> step1_lora.Step1Predictor:
    predictor = step1_lora.predictor_from_env()
    if predictor.adapter_dir is None or not predictor.adapter_dir.is_dir():
        raise FileNotFoundError("Шаг 1 требует адаптер Qwen")
    return predictor


def _generator(provider: str, call: Call, key: str, messages: list[dict[str, str]]) -> Generate:
    if provider in (Control.LOCAL, Control.BASE):
        predictor = _local()
        # Обычный generate_raw уже закрывает скобки и тем самым скрывает обрывы.
        return lambda index: predictor._generate_raw(messages, index)

    prompt = "\n\n".join(message["content"] for message in messages)
    return lambda index: call(provider, f"{key}-{index + 1}", prompt)


def _sample(generate: Generate, attempts: int) -> list[Attempt]:
    if attempts < 1:
        raise ValueError("Шагу 1 нужна хотя бы одна попытка")
    result = []
    for index in range(attempts):
        attempt = _measure(generate, index)
        result.append(attempt)
        if attempt.parsed is not None:
            break
    return result


def predict(provider: str, call: Call, key: str, text: str, state: dict | None,
            attempts: int = 2) -> Step1Response:
    """Для сквозного прогона при создании дома."""
    messages = step1_lora.format_step1_messages(text, state)
    result = _sample(_generator(provider, call, key, messages), attempts)[-1]
    if result.parsed is None:
        raise RuntimeError(result.failure or "Шаг 1 не выдал Step1Response")
    return result.parsed


def _exact(attempt: Attempt, record: CorpusRecord) -> bool:
    gold, pred = record.response, attempt.parsed
    return (pred is not None and pred.patch == gold.patch and pred.wall_ops == gold.wall_ops
            and pred.action == gold.action and sorted(pred.unsupported) == sorted(gold.unsupported))


def _metrics(provider: str, records: list[CorpusRecord], trials: dict[str, list[Attempt]],
             first: bool) -> dict:
    def score(rec: CorpusRecord) -> tuple[Step1Response | str, float]:
        items = trials[rec.id][:1] if first else trials[rec.id]
        return items[-1].parsed or "", sum(a.ms for a in items)

    result = asdict(step1_eval.evaluate_predictor(provider, records, score))
    chosen = [items[0 if first else -1] for items in trials.values()]
    result["raw_json"] = sum(a.raw_json for a in chosen) / len(records)
    result["raw_schema"] = sum(a.raw_schema for a in chosen) / len(records)
    pairs = zip(chosen, records, strict=True)
    result["exact_patch_ops"] = sum(_exact(a, rec) for a, rec in pairs) / len(records)
    # При возобновлении время чтения кеша не равно задержке API. Её даёт журнал вызовов.
    if provider not in Control:
        result["latency_ms"] = None
    modes = Counter(rec.mode for rec in records)
    for field, mode in (("safety_refusal", ModeKind.SAFETY), ("edit_preservation", ModeKind.EDIT),
                        ("hallucination_rate", ModeKind.EDIT)):
        if not modes[mode]:
            result[field] = None
    return result


@dataclass(frozen=True)
class _Bench:
    cfg: Config
    call: Call
    attempts: int

    def sample(self, provider: str, key: str, text: str, state: dict | None) -> list[Attempt]:
        if provider == Control.RULE:
            def rule(index: int) -> str:
                return edit.stub_edit(text, state or {}, self.cfg).model_dump_json()
            return _sample(rule, 1)
        messages = step1_lora.format_step1_messages(text, state)
        return _sample(_generator(provider, self.call, key, messages), self.attempts)

    def evaluate(self, folder: Path, provider: str, records: list[CorpusRecord]) -> dict:
        trials = {}
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / f"{provider}.jsonl").open("w", encoding="utf-8") as log:
            for rec in records:
                key = f"text-{folder.name}-{rec.id}"
                items = self.sample(provider, key, rec.prompt, rec.state)
                trials[rec.id] = items
                row = {"id": rec.id, "mode": rec.mode, "attempts": [a.trace() for a in items]}
                print(json.dumps(row, ensure_ascii=False), file=log, flush=True)
        return {
            "n": len(records),
            "attempts": sum(map(len, trials.values())),
            "call_errors": sum(a.failure is not None for items in trials.values() for a in items),
            "first": _metrics(provider, records, trials, True),
            "final": _metrics(provider, records, trials, False),
        }

    def dialogue(self, folder: Path, provider: str,
                 chains: list[step1_eval.MultiTurnChain]) -> dict:
        base = build.sample(0, self.cfg).sheet
        history: list[dict] = []
        valid = successes = 0

        def turn(prompt: str, state: dict) -> Step1Response | str:
            nonlocal valid
            key = f"text-dialogue-{len(history)}"
            items = self.sample(provider, key, prompt, state)
            history.append({"key": key, "attempts": [a.trace() for a in items]})
            valid += items[-1].parsed is not None
            return items[-1].parsed or ""

        scores = []
        for chain in chains:
            before = valid
            score = step1_eval.evaluate_multi_turn(base, [chain], turn, self.cfg)
            scores.append(score)
            successes += score == 1 and valid - before == len(chain.turns)
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{provider}.json"
        path.write_text(json.dumps(history, ensure_ascii=False), encoding="utf-8")
        return {"n": len(chains), "turns": len(history), "valid_turns": valid,
                "successful_chains": successes, "mean_final_retention": sum(scores) / len(scores)}


def preflight() -> None:
    """До первого внешнего вызова проверяем локальную генерацию с адаптером и грамматикой."""
    predictor = _local()
    messages = step1_lora.format_step1_messages("Построй двухэтажный дом.")
    response = step1_lora._validated(predictor._generate_raw(messages, 0))
    if response is None or response.patch.is_empty() or response.action:
        raise RuntimeError("Проба Qwen не вернула параметры дома")


def _records(limit: int) -> dict[str, list[CorpusRecord]]:
    datasets = {}
    for dataset, path in DATASETS.items():
        records = read_jsonl(path)[:limit or None]
        if not records or len({rec.id for rec in records}) != len(records):
            raise ValueError(f"{path}: пустой корпус или дубли идентификаторов")
        datasets[dataset] = records
    return datasets


def _chains(limit: int, multi_turn: bool) -> list[step1_eval.MultiTurnChain]:
    return step1_eval.default_multi_turn_chains()[:limit or None] if multi_turn else []


def budget(limit: int, attempts: int = 2, *, multi_turn: bool = False) -> int:
    """Верхняя граница запросов на одного внешнего участника по выбранным корпусам."""
    commands = sum(map(len, _records(limit).values()))
    turns = sum(len(chain.turns) for chain in _chains(limit, multi_turn))
    return attempts * (commands + turns)


def run(cfg: Config, out: Path, providers: list[str], call: Call, limit: int, *,
        local: bool = True, attempts: int = 2, multi_turn: bool = False) -> dict:
    """Лимит на каждый корпус. Для базовой Qwen снимаем только адаптер с той же модели."""
    bench = _Bench(cfg, call, attempts)
    datasets, chains = _records(limit), _chains(limit, multi_turn)
    result: dict[str, dict] = {dataset: {} for dataset in datasets}
    if chains:
        result["multi_turn"] = {}
    controls = [Control.RULE, Control.LOCAL, Control.BASE] if local else [Control.RULE]
    for provider in [*controls, *providers]:
        context = nullcontext()
        if provider == Control.BASE:
            model, _ = step1_lora.predictor_from_env()._ensure_loaded()
            context = model.disable_adapter()
        with context:
            for dataset, records in datasets.items():
                result[dataset][provider] = bench.evaluate(out / dataset, provider, records)
            if chains:
                folder = out / "multi_turn"
                result["multi_turn"][provider] = bench.dialogue(folder, provider, chains)
    return result
