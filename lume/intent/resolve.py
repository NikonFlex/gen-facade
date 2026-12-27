"""Проверка обязательных условий и выбор совместимого подмножества рецепта."""

from lume.contracts.inputs import HouseSpec, PlanIR, UserOverride
from lume.contracts.style_registry import (
    CellEvidenceCode,
    RecipeOrigin,
    ResolvedRecipeEntry,
    StyleRegistry,
    load_style_registry,
    resolve_profile_recipe,
)
from lume.intent.address import bind_openings
from lume.intent.models import (
    Conflict,
    IntentContext,
    IntentRefusal,
    OverrideField,
    ParsedBrief,
    Reason,
    ResolvedIntent,
    WarningCode,
)


def _required(overrides: tuple[UserOverride, ...], plan: PlanIR) -> frozenset[int]:
    windows = {w.opening_id: w for w in plan.openings}
    ids = set()
    mismatches = []
    for change in overrides:
        field = OverrideField(change.field_name)
        if field in (OverrideField.ITEM, OverrideField.LEGACY_ITEM):
            ids.add(int(change.value_text))
        elif field is not OverrideField.STOREYS:
            key = change.target_id
            if key not in windows or getattr(windows[key], field.value) != float(change.value_text):
                mismatches.extend((key, field))
    if mismatches:
        raise Conflict(Reason.FIXED_OPENING, *mismatches)
    return frozenset(ids)


def _priority(entry: ResolvedRecipeEntry) -> tuple[bool, bool, bool, int]:
    return (
        entry.origin is not RecipeOrigin.DIRECT_USER_OVERRIDE,
        entry.evidence is not CellEvidenceCode.ATTESTED_E,
        entry.evidence is not CellEvidenceCode.ATTESTED_V,
        entry.item_id,
    )


def _select(
    registry: StyleRegistry, profile: int, required: frozenset[int], warnings: list[WarningCode]
) -> tuple[ResolvedRecipeEntry, ...]:
    excludes = {item.item_id: set(item.excludes) for item in registry.items}
    if required - excludes.keys() or profile not in {p.profile_id for p in registry.profiles}:
        raise Conflict(Reason.INVALID_VALUE, "catalog_item_id", "style_profile_id")
    conflicts = {key for key in required if excludes[key] & required}
    if conflicts:
        raise Conflict(Reason.EXCLUDES, *map(str, sorted(conflicts)))
    entries = resolve_profile_recipe(registry, profile, user_override_ids=required)
    chosen: set[int] = set()
    for entry in sorted((e for e in entries if e.enabled), key=_priority):
        rivals = excludes[entry.item_id] & chosen
        if rivals:
            warnings.append(
                WarningCode.USER_PRIORITY if rivals & required else WarningCode.E_BEFORE_V
            )
        else:
            chosen.add(entry.item_id)
    return tuple(e.model_copy(update={"enabled": e.item_id in chosen}) for e in entries)


def _assemble(parsed: ParsedBrief, plan: PlanIR, context: IntentContext) -> ResolvedIntent:
    clauses = bind_openings(parsed, plan, context)
    required = _required(parsed.user_overrides, plan)
    warnings = [WarningCode.GRID_PRIORITY] if parsed.texture.muntin_overrides_pitch else []
    registry = context.registry if context.registry is not None else load_style_registry()
    recipe = _select(registry, parsed.style_profile_id, required, warnings)
    spec = HouseSpec(
        house_id=plan.plan_id,
        full_storeys=max(count for _, count in parsed.wing_storeys),
        has_attic=parsed.has_attic,
        style_profile_id=parsed.style_profile_id,
        palette=parsed.palette,
        texture=parsed.texture,
        photo_reference_sha256=parsed.photo_reference_sha256,
        selected_catalog_item_ids=tuple(e.item_id for e in recipe if e.enabled),
        user_overrides=parsed.user_overrides,
    )
    return ResolvedIntent(
        spec=spec,
        clauses=clauses,
        recipe=recipe,
        warnings=tuple(warnings),
        hard_catalog_ids=tuple(sorted(required)),
        wing_storeys=parsed.wing_storeys,
        roof_request=parsed.roof_request,
    )


def resolve_house_spec(
    parsed: ParsedBrief | IntentRefusal, plan: PlanIR, context: IntentContext
) -> ResolvedIntent | IntentRefusal:
    """Только явный выбор пользователя входит в hard_catalog_ids."""
    if isinstance(parsed, IntentRefusal):
        return parsed
    try:
        return _assemble(parsed, plan, context)
    except Conflict as error:
        return error.refusal
    except ValueError:
        return IntentRefusal(reason=Reason.INVALID_VALUE, fields=("user_overrides",))
