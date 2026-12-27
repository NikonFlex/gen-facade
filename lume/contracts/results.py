"""Выходные IR-контракты: GenerationResult, FacadeSheet, ExportManifest и BenchmarkInput."""

from __future__ import annotations

import re

from pydantic import BaseModel, Field, model_validator

from lume.contracts.base import FROZEN_CONFIG, SCHEMA_VERSION, Transform4x4
from lume.contracts.enums import (
    TERMINAL_SEARCH_STATUSES,
    AblationRowId,
    BenchmarkPanel,
    OutcomeClass,
    PresentationBiome,
    RoofKind,
    RoofStackKind,
    SearchStatus,
    SiteProvenance,
    StyleEvidence,
    UncertaintyKind,
)

MIN_RELIABILITY_HOUSES = 299
A3_WIDTH_MM = 420.0
A3_HEIGHT_MM = 297.0
FLAT_ROOF_MIN_CHIMNEY_M = 2.0
SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")
CAD_LIBRARY_STACK: tuple[str, ...] = ("reportlab", "ifcopenshell", "ezdxf", "trimesh")
REQUIRED_EXPORT_ARTIFACTS: tuple[str, ...] = tuple(
    (
        "facade.svg ar_sheet.pdf model.ifc drawing.dxf mesh.obj mesh.glb "
        "schedule.csv openings_instances.json genplan3d_exchange.json"
    ).split()
)


class GenerationResult(BaseModel):
    """Терминальный исход поиска портфеля фасадов."""

    model_config = FROZEN_CONFIG

    schema_version: str = SCHEMA_VERSION
    search_status: SearchStatus
    site_provenance: SiteProvenance
    insolation_certified: bool
    z_minus: float = Field(ge=0)
    z_plus_max: float = Field(ge=0)
    portfolio_sheet_ids: tuple[str, ...]
    uncertainty_kinds: frozenset[UncertaintyKind]
    lattice_hash: str
    quickxplain_core: tuple[str, ...]

    @model_validator(mode="after")
    def _check_terminal_invariants(self) -> GenerationResult:
        if self.search_status not in TERMINAL_SEARCH_STATUSES:
            raise ValueError(f"нетерминальный статус результата: {self.search_status}")
        if self.site_provenance is SiteProvenance.ASSUMED_FLAT_FREE and self.insolation_certified:
            raise ValueError("сертификация инсоляции невозможна при assumed_flat_free")
        if self.search_status is SearchStatus.COMPLETED and (
            self.z_minus <= 0 or not 1 <= len(self.portfolio_sheet_ids) <= 3
        ):
            raise ValueError("completed требует z_minus > 0 и 1..3 листов портфеля")
        if self.search_status is SearchStatus.CERTIFICATE_INCONCLUSIVE and (
            self.z_minus != 0 or self.z_plus_max <= 0
        ):
            raise ValueError("certificate_inconclusive требует z_minus == 0 и z_plus_max > 0")
        if self.search_status is SearchStatus.NEEDS_INPUT and not self.uncertainty_kinds:
            raise ValueError("needs_input требует непустое uncertainty_kinds")
        if self.search_status is SearchStatus.INFEASIBLE_ON_LATTICE and (
            not SHA256_HEX_RE.fullmatch(self.lattice_hash) or not self.quickxplain_core
        ):
            raise ValueError(
                "infeasible_on_lattice требует SHA-256 lattice_hash и quickxplain_core"
            )
        return self


class Wall2DRecord(BaseModel):
    """Плоская развёртка одной стены листа фасадов."""

    model_config = FROZEN_CONFIG

    wall_id: str
    width_m: float = Field(gt=0)
    height_m: float = Field(gt=0)


class Mesh3DRecord(BaseModel):
    """Сводные параметры полигональной сетки стены."""

    model_config = FROZEN_CONFIG

    mesh_id: str
    vertex_count: int = Field(ge=0)
    face_count: int = Field(ge=0)


class SheetItemRecord(BaseModel):
    """Элемент листа фасадов с отметкой стилевого подтверждения."""

    model_config = FROZEN_CONFIG

    item_id: str
    style_evidence: StyleEvidence
    label: str


class RoofStackRecord(BaseModel):
    """Кровельный стояк с разделением дымоходов, вентшахт и декора."""

    model_config = FROZEN_CONFIG

    stack_id: str
    kind: RoofStackKind
    height_above_roof_m: float = Field(gt=0)


class SheetWarning(BaseModel):
    """Машиночитаемое предупреждение листа фасадов."""

    model_config = FROZEN_CONFIG

    code: str
    message: str


class FacadeSheet(BaseModel):
    """Самодостаточный лист фасадов в 2D и 3D представлении."""

    model_config = FROZEN_CONFIG

    schema_version: str = SCHEMA_VERSION
    sheet_id: str
    roof_kind: RoofKind
    walls_2d: tuple[Wall2DRecord, ...]
    meshes_3d: tuple[Mesh3DRecord, ...]
    items: tuple[SheetItemRecord, ...]
    roof_stacks: tuple[RoofStackRecord, ...]
    biome: PresentationBiome
    warnings: tuple[SheetWarning, ...]
    removed_decor_reasons: tuple[str, ...]

    @model_validator(mode="after")
    def _check_flat_roof_chimneys(self) -> FacadeSheet:
        short = [
            stack.stack_id
            for stack in self.roof_stacks
            if self.roof_kind is RoofKind.FLAT
            and stack.kind is RoofStackKind.CHIMNEY
            and stack.height_above_roof_m < FLAT_ROOF_MIN_CHIMNEY_M
        ]
        if short:
            raise ValueError(f"дымоходы {short} ниже 2.0 м на плоской кровле")
        return self


class ExportManifest(BaseModel):
    """Манифест комплекта чертежей АР PDF A3 и CAD/BIM выгрузки."""

    model_config = FROZEN_CONFIG

    schema_version: str = SCHEMA_VERSION
    pdf_width_mm: float
    pdf_height_mm: float
    margin_left_mm: float
    margin_other_mm: float
    stamp_width_mm: float
    stamp_height_mm: float
    embedded_gost_font: str
    requires_sheet2: bool
    artifacts: tuple[str, ...]

    @model_validator(mode="after")
    def _check_sheet_and_artifacts(self) -> ExportManifest:
        if (self.pdf_width_mm, self.pdf_height_mm) != (A3_WIDTH_MM, A3_HEIGHT_MM):
            raise ValueError("лист PDF обязан соответствовать формату A3 (420x297 мм)")
        if not set(REQUIRED_EXPORT_ARTIFACTS).issubset(self.artifacts):
            raise ValueError("отсутствуют обязательные артефакты комплекта выгрузки")
        return self


class GenPlan3DExchange(BaseModel):
    """Версионированный контракт обмена проёмами с GenPlan 3D."""

    model_config = FROZEN_CONFIG

    schema_version: str = SCHEMA_VERSION
    exchange_id: str
    ifc_transform: Transform4x4
    openings_count: int = Field(ge=0)
    source_sheet_id: str


class BenchmarkInput(BaseModel):
    """Входная запись оценки панели бенчмарка и строки ablation."""

    model_config = FROZEN_CONFIG

    schema_version: str = SCHEMA_VERSION
    run_id: str
    panel: BenchmarkPanel
    outcome: OutcomeClass
    house_count: int = Field(ge=0)
    ablation_row_id: AblationRowId
