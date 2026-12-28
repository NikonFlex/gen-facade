"""Сверка сделанного с запросом и первичным свидетельством реестра."""

import re
from dataclasses import dataclass
from functools import cache
from statistics import mean

from lume import contracts
from lume.contracts.style_registry import RecipeOrigin, load_style_registry, resolve_profile_recipe

from .inputs import MetricsEvaluationInput


@dataclass(frozen=True, slots=True)
class BriefStyleAlignmentMetrics:
    brief_clauses_satisfied_ratio: float
    style_attested_ratio: float | None
    style_palette_match: bool
    alignment_score: float
    decor_count: int


@cache
def _attested(profile: int) -> frozenset[int]:
    recipe = resolve_profile_recipe(load_style_registry(), profile)
    return frozenset(r.item_id for r in recipe if r.origin is RecipeOrigin.ATTESTED_SOURCE)


def _override(data: MetricsEvaluationInput, request: contracts.UserOverride) -> bool:
    field, value = request.field_name, request.value_text
    if field == "catalog_item_id":
        return any(str(d.catalog_item_id) == value for d in data.details.decor_placements)
    numeric = re.fullmatch(r"[+-]?(?:\d+\.?\d*|\.\d+)", value.strip())
    return any(
        o.opening_id == request.target_id
        and field in ("width_m", "height_m", "offset_m", "sill_m")
        and numeric is not None
        and abs(getattr(o, field) - float(value)) <= 1e-8
        for o in data.plan.openings
    ) or (
        field == "full_storeys"
        and any(
            request.target_id in ("house", w.wing_id) and str(w.full_storeys) == value
            for w in data.plan.wings
        )
    )


def alignment(data: MetricsEvaluationInput) -> BriefStyleAlignmentMetrics:
    spec, details = data.spec, data.details
    palette = spec.palette
    walls = [z for z in details.finish_zones if z.role is contracts.WallZoneRole.GROUND_STOREY]
    clauses = [
        max(w.full_storeys for w in data.plan.wings) == spec.full_storeys,
        bool(walls) and all(z.material == palette.primary_material for z in walls),
    ]
    if data.requested_roof is not None:
        clauses.append(data.sheet.roof_kind == data.requested_roof)
    clauses.extend(_override(data, r) for r in spec.user_overrides)
    overrides = {r.value_text for r in spec.user_overrides if r.field_name == "catalog_item_id"}
    evidence = contracts.StyleEvidence
    known = _attested(spec.style_profile_id)
    hits = [
        (d.style_evidence is evidence.ATTESTED and d.catalog_item_id in known)
        or (d.style_evidence is evidence.USER_OVERRIDE and str(d.catalog_item_id) in overrides)
        for d in details.decor_placements
    ]
    style = contracts.get_style_rule(spec.style_profile_id)
    match = (
        details.style_profile_id == spec.style_profile_id
        and palette == style.palette
        and details.roof_color == style.roof_color
        and bool(walls)
        and all(z.color == palette.primary_color for z in walls)
    )
    brief, verified = float(mean(clauses)), float(mean(hits)) if hits else None
    return BriefStyleAlignmentMetrics(brief, verified, match, (brief + match) / 2, len(hits))
