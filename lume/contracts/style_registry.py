"""Исполняемый реестр стилей 24x183, предикаты вместимости и честность рецепта."""

from __future__ import annotations

from collections.abc import Callable
from enum import StrEnum
from importlib import resources

from pydantic import BaseModel, ConfigDict

_DATA_PACKAGE = "lume.contracts.data"
_STYLE_RESOURCE = "styles_24x183.json"


class CellEvidenceCode(StrEnum):
    """Код подтверждённости позиции в профиле матрицы 24x183."""

    ATTESTED_E = "E"
    ATTESTED_V = "V"
    HYPOTHESIS_H = "H"
    UNATTESTED = "?"


class CatalogItemOwner(StrEnum):
    """Слой-владелец позиции каталога."""

    INTENT = "INTENT"
    MODEL = "MODEL"
    CAD = "CAD"


class CatalogItemScope(StrEnum):
    """Область применения позиции на здании или участке."""

    ENVELOPE = "ENVELOPE"
    WALL = "WALL"
    OPENING = "OPENING"
    ROOF = "ROOF"
    LIGHTING = "LIGHTING"
    SITE = "SITE"
    MEP = "MEP"
    MODE = "MODE"


class FallbackKind(StrEnum):
    """Детерминированная политика для неподтверждённых ячеек без явного override."""

    BASE_CONSTRUCTIVE = "BASE_CONSTRUCTIVE"
    OMIT = "OMIT"


class CapacityPredicateId(StrEnum):
    """Идентификатор исполняемого предиката вместимости G."""

    SHUTTER_SIDE_PIER = "SHUTTER_SIDE_PIER"
    HEAD_CLEARANCE = "HEAD_CLEARANCE"
    SILL_HEIGHT = "SILL_HEIGHT"
    PORTAL_SPAN = "PORTAL_SPAN"


class RayEffectKind(StrEnum):
    """Влияние позиции на лучевой расчёт освещённости."""

    NONE = "NONE"
    LOCAL_FACTOR = "LOCAL_FACTOR"
    ENVELOPE_SHADE = "ENVELOPE_SHADE"


class ExportTargetKind(StrEnum):
    """Целевой формат экспорта, в котором отражается позиция."""

    SVG = "SVG"
    JSON = "JSON"
    AR_PDF = "AR_PDF"
    IFC = "IFC"
    DXF = "DXF"
    MESH_3D = "MESH_3D"


class RecipeOrigin(StrEnum):
    """Происхождение решения о включении позиции в рецепт профиля."""

    ATTESTED_SOURCE = "ATTESTED_SOURCE"
    DETERMINISTIC_FALLBACK = "DETERMINISTIC_FALLBACK"
    DIRECT_USER_OVERRIDE = "DIRECT_USER_OVERRIDE"


_ATTESTED_CODES: frozenset[CellEvidenceCode] = frozenset({
    CellEvidenceCode.ATTESTED_E,
    CellEvidenceCode.ATTESTED_V,
})


class StyleProfile(BaseModel):
    """Описание одного из 24 стилевых профилей."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    profile_id: int
    label: str


class StyleCatalogItem(BaseModel):
    """Типизированная позиция каталога отделки и декора с матрицей 24 профилей."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    item_id: int
    name: str
    geometry_rule: str
    owner: CatalogItemOwner
    scope: CatalogItemScope
    fallback_policy: FallbackKind
    requires: tuple[int, ...]
    excludes: tuple[int, ...]
    geometry_predicate_id: CapacityPredicateId
    affects_rays: RayEffectKind
    export_targets: tuple[ExportTargetKind, ...]
    evidence_by_profile: dict[str, CellEvidenceCode]


class StyleRegistry(BaseModel):
    """Неизменяемый реестр профилей 24 и позиций 183."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    profiles: tuple[StyleProfile, ...]
    items: tuple[StyleCatalogItem, ...]


class ResolvedRecipeEntry(BaseModel):
    """Результат детерминированного разрешения одной позиции для профиля."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    item_id: int
    enabled: bool
    origin: RecipeOrigin
    evidence: CellEvidenceCode


class SlotGeometryProbe(BaseModel):
    """Проба геометрических зазоров проёма/узла для предикатов вместимости G."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    left_pier_m: float
    right_pier_m: float
    required_shutter_m: float
    head_clearance_m: float
    required_head_m: float
    sill_height_m: float
    required_sill_m: float
    span_width_m: float
    required_span_m: float


def _check_min(actual: float, required: float, label: str) -> tuple[bool, str]:
    if actual >= required:
        return True, ""
    return False, f"недостаточно {label}: {actual:.2f} м < {required:.2f} м"


_CAPACITY_RULES: dict[
    CapacityPredicateId,
    Callable[[SlotGeometryProbe], tuple[bool, str]],
] = {
    CapacityPredicateId.SHUTTER_SIDE_PIER: lambda s: _check_min(
        min(s.left_pier_m, s.right_pier_m),
        s.required_shutter_m,
        "бокового простенка под ставни",
    ),
    CapacityPredicateId.HEAD_CLEARANCE: lambda s: _check_min(
        s.head_clearance_m,
        s.required_head_m,
        "верхнего зазора над проёмом",
    ),
    CapacityPredicateId.SILL_HEIGHT: lambda s: _check_min(
        s.sill_height_m,
        s.required_sill_m,
        "высоты под проёмом",
    ),
    CapacityPredicateId.PORTAL_SPAN: lambda s: _check_min(
        s.span_width_m,
        s.required_span_m,
        "ширины пролёта",
    ),
}


def load_style_registry() -> StyleRegistry:
    """Загрузить упакованный реестр стилей 24x183 из ресурсов пакета."""
    raw = resources.files(_DATA_PACKAGE).joinpath(_STYLE_RESOURCE).read_text(encoding="utf-8")
    return StyleRegistry.model_validate_json(raw)


def _check_override_conflicts(
    items: tuple[StyleCatalogItem, ...],
    overrides: frozenset[int],
) -> None:
    conflicts = [
        (item.item_id, sorted(set(item.excludes) & overrides))
        for item in items
        if item.item_id in overrides and (set(item.excludes) & overrides)
    ]
    if conflicts:
        detail = "; ".join(f"{item_id} исключает {clash}" for item_id, clash in conflicts)
        raise ValueError(f"конфликт overrides: {detail}")


def _resolve_item(
    item: StyleCatalogItem,
    profile_key: str,
    overrides: frozenset[int],
) -> ResolvedRecipeEntry:
    code = item.evidence_by_profile[profile_key]
    if item.item_id in overrides:
        return ResolvedRecipeEntry(
            item_id=item.item_id,
            enabled=True,
            origin=RecipeOrigin.DIRECT_USER_OVERRIDE,
            evidence=code,
        )
    if code in _ATTESTED_CODES:
        return ResolvedRecipeEntry(
            item_id=item.item_id,
            enabled=True,
            origin=RecipeOrigin.ATTESTED_SOURCE,
            evidence=code,
        )
    enabled = item.fallback_policy is FallbackKind.BASE_CONSTRUCTIVE
    return ResolvedRecipeEntry(
        item_id=item.item_id,
        enabled=enabled,
        origin=RecipeOrigin.DETERMINISTIC_FALLBACK,
        evidence=code,
    )


def resolve_profile_recipe(
    registry: StyleRegistry,
    profile_id: int,
    *,
    user_override_ids: frozenset[int] = frozenset(),
) -> tuple[ResolvedRecipeEntry, ...]:
    """Детерминированно разрешить рецепт всех 183 позиций для профиля 1..24."""
    valid_ids = {profile.profile_id for profile in registry.profiles}
    if profile_id not in valid_ids:
        raise ValueError(f"неизвестный идентификатор профиля: {profile_id}")
    _check_override_conflicts(registry.items, user_override_ids)
    profile_key = str(profile_id)
    return tuple(_resolve_item(item, profile_key, user_override_ids) for item in registry.items)


def evaluate_capacity_predicate(
    predicate_id: CapacityPredicateId,
    slot: SlotGeometryProbe,
) -> tuple[bool, str]:
    """Проверить геометрическую вместимость узла по предикату G."""
    rule = _CAPACITY_RULES[predicate_id]
    return rule(slot)


__all__ = [
    "CapacityPredicateId",
    "CatalogItemOwner",
    "CatalogItemScope",
    "CellEvidenceCode",
    "ExportTargetKind",
    "FallbackKind",
    "RayEffectKind",
    "RecipeOrigin",
    "ResolvedRecipeEntry",
    "SlotGeometryProbe",
    "StyleCatalogItem",
    "StyleProfile",
    "StyleRegistry",
    "evaluate_capacity_predicate",
    "load_style_registry",
    "resolve_profile_recipe",
]
