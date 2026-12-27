"""Неизменяемые снимки поиска. Студия не управляет переходами конвейера."""

from html import escape
from math import isfinite
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from lume.contracts import (
    TERMINAL_SEARCH_STATUSES,
    GenerationResult,
    RefusalCode,
    SearchStatus,
    StyleEvidence,
)
from lume.contracts.style_registry import CellEvidenceCode, RecipeOrigin, ResolvedRecipeEntry
from lume.inference import Decision


class Snapshot(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)


class Waiting(Snapshot):
    status: SearchStatus

    @model_validator(mode="after")
    def check_wait(self) -> Self:
        if self.status in TERMINAL_SEARCH_STATUSES:
            raise ValueError("Ожидался нетерминальный статус")
        return self


class HeightQuery(Snapshot):
    neighbor_id: str = Field(min_length=1)
    critical_height_m: float = Field(ge=0)


class RunCard(Snapshot):
    result: GenerationResult
    z_plus_mask: float
    decision: Decision | None = None
    detail: str = ""
    query: HeightQuery | None = None
    recipe: tuple[ResolvedRecipeEntry, ...] = ()

    @model_validator(mode="after")
    def check_card(self) -> Self:
        status = self.result.search_status
        upper = self.result.z_plus_max
        if not isfinite(upper) or not self.result.z_minus <= self.z_plus_mask <= upper:
            raise ValueError("Нарушен порядок сертификатов")
        if status is SearchStatus.CERTIFICATE_INCONCLUSIVE and self.z_plus_mask == 0:
            raise ValueError("Нулевая маска исключает неопределённый сертификат")
        if status is SearchStatus.INFEASIBLE_ON_LATTICE and self.z_plus_mask > 0:
            raise ValueError("Нет доказательства неразрешимости")
        if self.query is not None and status is not SearchStatus.NEEDS_INPUT:
            raise ValueError("Запрос данных вне NEEDS_INPUT")
        if self.decision is not None and (
            self.decision is not Decision.BUDGET_EXHAUSTED or status is not SearchStatus.CANCELLED
        ):
            raise ValueError("Допустима только причина исчерпания бюджета при отмене")
        _check_recipe(self.recipe)
        return self


def _check_recipe(recipe: tuple[ResolvedRecipeEntry, ...]) -> None:
    if len({item.item_id for item in recipe}) != len(recipe):
        raise ValueError("Повтор позиции рецепта")
    for item in recipe:
        confirmed = item.evidence in (CellEvidenceCode.ATTESTED_E, CellEvidenceCode.ATTESTED_V)
        if item.origin is not RecipeOrigin.DIRECT_USER_OVERRIDE and (
            confirmed != (item.origin is RecipeOrigin.ATTESTED_SOURCE)
        ):
            raise ValueError("Источник не соответствует подтверждению позиции")


def _style(item: ResolvedRecipeEntry) -> str:
    match item.origin:
        case RecipeOrigin.ATTESTED_SOURCE:
            label = item.evidence.name
        case RecipeOrigin.DETERMINISTIC_FALLBACK:
            label = item.origin.name
        case RecipeOrigin.DIRECT_USER_OVERRIDE:
            label = StyleEvidence.USER_OVERRIDE.name
    return f"<li>#{item.item_id} · {label} · {item.evidence.value}</li>"


_EXPLANATIONS = {
    RefusalCode.INVALID_PLAN: "Ошибка плана",
    RefusalCode.INVALID_SITE: "Ошибка участка",
    RefusalCode.INVALID_SPEC: "Ошибка параметров дома",
    RefusalCode.INFEASIBLE: "На решётке нет решения",
    RefusalCode.CERTIFICATE_INCONCLUSIVE: "Сертификат не определён",
    RefusalCode.NEEDS_INPUT: "Нужно уточнить входные данные",
    RefusalCode.BUDGET_EXCEEDED: "Исчерпан бюджет поиска",
}


def _refusal(code: RefusalCode) -> str:
    return f"<p>{code.value} · {_EXPLANATIONS[code]}</p>"


def _outcome(card: RunCard) -> str:
    result = card.result
    match result.search_status:
        case SearchStatus.COMPLETED:
            return escape(", ".join(result.portfolio_sheet_ids))
        case SearchStatus.CERTIFICATE_INCONCLUSIVE:
            return _refusal(RefusalCode.CERTIFICATE_INCONCLUSIVE)
        case SearchStatus.INFEASIBLE_ON_LATTICE:
            core = escape(", ".join(result.quickxplain_core))
            return (
                _refusal(RefusalCode.INFEASIBLE) + f"QuickXPlain · {core} · {result.lattice_hash}"
            )
        case SearchStatus.NEEDS_INPUT:
            kinds = ", ".join(sorted(result.uncertainty_kinds))
            return _refusal(RefusalCode.NEEDS_INPUT) + kinds
    if card.decision is Decision.BUDGET_EXHAUSTED:
        return card.decision.name + _refusal(RefusalCode.BUDGET_EXCEEDED)
    return "Поиск отменён"


type Run = RunCard | Waiting | RefusalCode


def render_run(run: Run) -> str:
    if isinstance(run, RefusalCode):
        return _refusal(run)
    if isinstance(run, Waiting):
        label = "PENDING · " if run.status is SearchStatus.QUEUED else ""
        return f"<article>{label}{run.status.name}</article>"
    result = run.result
    query = ""
    if run.query is not None:
        name = escape(run.query.neighbor_id)
        query = f"<p>Active Height Query · {name} · {run.query.critical_height_m} м</p>"
    evidence = "".join(_style(item) for item in run.recipe)
    return (
        f"<article><h2>{result.search_status.name}</h2>{_outcome(run)}"
        f"<p>{escape(run.detail)}</p><p>Z- = {result.z_minus} · Z+_mask = {run.z_plus_mask}"
        f" · Z+_max = {result.z_plus_max}</p>{query}<ul>{evidence}</ul></article>"
    )
