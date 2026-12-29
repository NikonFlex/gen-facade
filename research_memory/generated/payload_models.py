"""Сгенерировано research_memory.codegen из contract.json — руками не править."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ProtocolPayload(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True)

    question: str = Field(min_length=1)
    method: str = Field(min_length=1)
    code_revision: str = Field(min_length=1)
    dataset_split: str = Field(min_length=1)
    weights: str = Field(min_length=1)
    settings: dict[str, Any]
    metrics: list[str]
    budget: dict[str, Any]
    seed: int
    diff_description: str | None = None
    reproduces_run_id: str | None = None
    reason: str | None = None
    retry_of_run_id: str | None = None

class ResultPayload(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True)

    executor: str = Field(min_length=1)
    measurements: dict[str, Any]
    conclusion: str = Field(min_length=1)
    limitations: list[str]
    dead_ends: list[str]
    next_question: str = Field(min_length=1)
