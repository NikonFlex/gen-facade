"""Параметры одного запуска. Веса или аналитический режим выбирает вызывающий."""

from collections.abc import Mapping, Set
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from pydantic import TypeAdapter

from lume import cad, compiler, contracts, geometry, inference, ingest, intent, model, rays


class ProviderMode(StrEnum):
    ANALYTIC_PRIOR = "analytic_prior"
    MASKGIT = model.Architecture.MASKGIT.value
    AR = model.Architecture.AR.value


@dataclass(frozen=True, kw_only=True)
class Inpainting:
    """Сохранить указанные слоты и все проёмы указанных стен из предыдущего решения."""

    reference: compiler.Solution
    slots: Set[str] = frozenset()
    walls: Set[str] = frozenset()


@dataclass(frozen=True, kw_only=True)
class Lighting:
    """Порог комнаты и запроса высоты в мклк. Навесы заданы от чистого пола."""

    threshold_ulx: int = 150_000_000
    delta_ulx: int = 1
    local: rays.LocalShade = rays.LocalShade()
    attached: tuple[rays.ShadeMesh, ...] = ()
    azimuths: int = 8
    elevations: int = 4
    fence_height_m: float = 0
    observers: Mapping[str, frozenset[str]] | None = None
    views: Mapping[str, frozenset[str]] | None = None


@dataclass(frozen=True, kw_only=True)
class GenerationRequest:
    plan: bytes
    mode: contracts.PlanMode
    brief: str
    provider_mode: ProviderMode
    seed: int
    site: bytes | None = None
    input_format: contracts.InputFormat = contracts.InputFormat.METRIC_JSON
    plan_options: ingest.PlanOptions = ingest.PlanOptions()
    dialogue: intent.BriefOptions = intent.BriefOptions()
    lattice: geometry.LatticeOptions = geometry.LatticeOptions(spacing_m=4, cap=3)
    mask: Inpainting | None = None
    lighting: Lighting = Lighting()
    limits: compiler.CompileLimits = compiler.CompileLimits()
    checkpoint: Path | None = None
    expected_sha256: str | None = None
    device: str = "cpu"
    particles: int = 16
    budget: inference.Budget | None = None
    k: int = 3
    export_dir: Path | None = None
    font_bytes: bytes = b""
    wall_thickness_m: float = 0.25
    yard: contracts.YardLayout | None = None
    lighting_mode: cad.model.Lighting = cad.model.Lighting.DAY
    sheet_options: compiler.SheetOptions = compiler.SheetOptions()

    def __post_init__(self) -> None:
        if type(self.k) is not int or not 1 <= self.k <= 3:
            raise ValueError("Размер портфеля должен быть от 1 до 3")


_TRACE = TypeAdapter(inference.SearchOutcome | None)


@dataclass(frozen=True, kw_only=True)
class Portfolio:
    result: contracts.GenerationResult
    resolved: intent.ResolvedIntent
    assessments: tuple[rays.HeightAssessment, ...]
    compiled: compiler.Compilation | None = None
    outcome: inference.SearchOutcome | None = None
    solutions: tuple[compiler.Solution, ...] = ()
    manifests: tuple[contracts.ExportManifest, ...] = ()

    @property
    def z_plus_mask(self) -> float | None:
        return None if self.outcome is None else self.outcome.certificates.z_plus_mask

    @property
    def trace_bytes(self) -> bytes:
        return _TRACE.dump_json(self.outcome)
