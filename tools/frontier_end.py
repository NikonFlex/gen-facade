"""gf#162. Парный прогон от SVG и текста до листа. Манифест — список {id, svg, text}.

Пути SVG относительно манифеста. В комплекте два учебных плана для проверки стенда.
Для итогового замера нужен отдельный набор с проверенными утверждениями текста.
"""

import json
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NamedTuple

from pydantic import BaseModel, Field, TypeAdapter

from genfacade import llm, pipeline, validate
from genfacade.config import Config
from genfacade.metrics import prompt
from genfacade.models import bridge
from genfacade.models.step1_schema import Step1Response
from genfacade.models.stub import ModelError
from genfacade.schema import FacadeSheet, Mode, Plan, Refusal, Refused, Rule
from tools import frontier_layout, frontier_text

LOCAL = frontier_text.Control.LOCAL
TEXT_ATTEMPTS = 2


class Case(BaseModel, extra="forbid", str_strip_whitespace=True):
    id: str = Field(pattern=r"^[\w-]+$")
    svg: Path
    text: str = Field(min_length=1)


def _cases(manifest: Path, limit: int) -> list[Case]:
    cases = TypeAdapter(list[Case]).validate_json(manifest.read_text())
    if not cases or len({c.id for c in cases}) != len(cases) or limit < 0:
        raise ValueError("Нужны непустая выборка, уникальные id и неотрицательный лимит")
    return [c.model_copy(update={"svg": manifest.parent / c.svg})
            for c in (cases[:limit] if limit else cases)]


def inputs(manifest: Path, limit: int) -> list[Path]:
    return [c.svg for c in _cases(manifest, limit)]


def budget(cfg: Config, manifest: Path, limit: int, attempts: int = 3) -> int:
    """Потолок на поставщика. Текст один раз с повторами на дом. Раскладка с двумя
    источниками параметров. В parts.levels есть максимум две высоты — дом и крылья.
    """
    if attempts < 1:
        raise ValueError("Лимит попыток должен быть положительным")
    cases = _cases(manifest, limit)
    units = 0
    for case in cases:
        claims = prompt.parse_claims(case.text, cfg.models.spec)
        if not any(c.kind is not prompt.ClaimKind.UNVERIFIABLE for c in claims):
            raise ValueError(f"{case.id} — нет проверяемых утверждений")
        svg = case.svg.read_text()
        for mode in Mode:
            plan = pipeline.preprocess(svg, mode, cfg.plan)
            units += 2 if len(plan.wings) > 1 else 1
    return TEXT_ATTEMPTS * len(cases) + 2 * attempts * units


class Pair(NamedTuple):
    step1: str
    step4: str


def _pairs(providers: list[str]):
    yield Pair(LOCAL, LOCAL)
    for name in providers:
        yield Pair(name, LOCAL)
        yield Pair(LOCAL, name)
        yield Pair(name, name)


class _Session(bridge.Session):
    """Подмена только точек вызова обеих моделей. Все шесть шагов ведёт pipeline."""

    answer: Step1Response
    model: Any
    cfg: Config

    def text(self, prompt, state) -> Step1Response:
        if self.answer.fallback or self.answer.action:
            raise ModelError(Refusal.INVALID_REQUEST, "Требуется исходный ответ создания")
        return self.answer

    def request(self, route: str, **fields) -> dict:
        if route != "/layout" or self.model is None:
            raise ModelError(Refusal.MODEL_MISSING, route)
        bare = FacadeSheet.model_validate(fields["bare"])
        req = pipeline.PlanRun.model_validate(fields["request"])
        return pipeline.layout(bare, req, self.cfg, model=self.model)._asdict()


def _evaluate(folder: Path, cfg: Config, text: str) -> dict:
    sheet = FacadeSheet.model_validate_json((folder / pipeline.SHEET_JSON).read_text())
    plan = Plan.model_validate_json((folder / pipeline.PLAN_JSON).read_text())
    complete = [f.side for f in sheet.facades] == plan.sides
    errors = validate.errors(validate.validate(sheet, cfg.checks))
    svg = (folder / pipeline.SHEET).read_text()
    svg_errors = validate.errors(validate.validate_svg(svg, sheet, cfg.checks))
    claims = prompt.evaluate(text, sheet, cfg)
    return {
        "json_valid": True, "svg_valid": all(e.rule is not Rule.SVG_PARSE for e in svg_errors),
        "complete": complete, "errors": [e.rule for e in errors],
        "svg_errors": [e.rule for e in svg_errors],
        "claims": [{"clause": r.claim.clause, "kind": r.claim.kind, "passed": r.passed}
                   for r in claims.results],
        "claim_coverage": claims.coverage, "claim_score": claims.score,
        "success": complete and not errors and not svg_errors and claims.score == 1,
    }


def _generate(session: _Session, case: Case, mode: Mode, folder: Path) -> dict:
    req = pipeline.PlanRun(plan=case.svg.name, text=case.text, mode=mode)
    token = bridge.current.set(session)
    try:
        pipeline.generate(req, case.svg.read_text(), folder, session.cfg)
    finally:
        bridge.current.reset(token)
    return _evaluate(folder, session.cfg, case.text)


@dataclass
class _Experiment:
    cfg: Config
    out: Path
    call: Callable
    model: Any
    pool: llm.Pool
    prepared: dict | None = None

    def predict(self, case: Case, provider: str) -> Step1Response | Refused:
        if self.prepared is not None and provider == LOCAL:
            answer = self.prepared[case.id]
            if "failure" in answer:
                return ModelError(Refusal.MODEL_NO_ANSWER, answer["failure"])
            return Step1Response.model_validate(answer)
        try:
            return frontier_text.predict(provider, self.call, f"end-{case.id}-text", case.text,
                                         None, attempts=TEXT_ATTEMPTS)
        except Refused as exc:
            return exc
        except RuntimeError as exc:
            return ModelError(Refusal.MODEL_NO_ANSWER, str(exc))

    def measure(self, case: Case, pair: Pair, mode: Mode, answer: Step1Response | Refused) -> dict:
        folder = self.out / case.id / mode / pair.step1 / pair.step4
        try:
            if isinstance(answer, Refused):
                return {"success": False, "refusal": answer.record()}
            model = self.model
            if pair.step4 != LOCAL:
                key = f"end-{case.id}-{mode}-{pair.step1}-layout"
                model = frontier_layout.external(pair.step4, self.call, self.pool, key)
            session = _Session(label=pair.step1, native=True, answer=answer,
                               model=model, cfg=self.cfg)
            return _generate(session, case, mode, folder)
        except Refused as exc:
            return {"success": False, "refusal": exc.record()}
        except (ValueError, RuntimeError) as exc:
            return {"success": False, "refusal": {"code": type(exc).__name__, "detail": str(exc)}}

    def rows(self, case: Case, providers: list[str]):
        answers = {p: self.predict(case, p) for p in [LOCAL, *providers]}
        for pair in _pairs(providers):
            for mode in Mode:
                row = self.measure(case, pair, mode, answers[pair.step1])
                yield {"id": case.id, "mode": mode, **pair._asdict(), **row}


def _summary(rows: list[dict]) -> list[dict]:
    groups = defaultdict(list)
    for row in rows:
        groups[row["mode"], row["step1"], row["step4"]].append(row["success"])
    return [{"mode": mode, "step1": first, "step4": fourth, "n": len(hits),
             "successes": sum(hits), "success_rate": sum(hits) / len(hits)}
            for (mode, first, fourth), hits in groups.items()]


def run(cfg: Config, out: Path, providers: list[str], call, limit: int, *,
        manifest: Path, attempts: int = 3, prepared: dict | None = None) -> dict:
    budget(cfg, manifest, limit, attempts)
    model = frontier_layout.local_model(cfg)
    settings = cfg.models.layout.model_copy(update={
        "attempts": attempts, "best_of": 1, "wall_retry": False})
    cfg = cfg.model_copy(update={"models": cfg.models.model_copy(update={"layout": settings})})
    experiment = _Experiment(cfg, out, call, model, llm.Pool.load(cfg), prepared)
    rows = [r for case in _cases(manifest, limit) for r in experiment.rows(case, providers)]
    result = {"rows": rows, "summary": _summary(rows)}
    out.mkdir(parents=True, exist_ok=True)
    (out / "end.json").write_text(json.dumps(result, indent=2, ensure_ascii=False))
    return result
