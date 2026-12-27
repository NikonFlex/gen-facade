"""Проверки до сборки листа и после привязки декора."""

from collections.abc import Mapping, Sequence
from enum import StrEnum

from pydantic import BaseModel, Field

from lume.contracts.base import FROZEN_CONFIG
from lume.contracts.enums import PlanMode, RoofKind, RoofStackKind
from lume.contracts.inputs import CatalogItemId, PlanIR
from lume.contracts.results import (
    FLAT_ROOF_MIN_CHIMNEY_M,
    FacadeSheet,
    RoofStackRecord,
    SheetWarning,
)
from lume.contracts.style_registry import (
    CatalogItemScope,
    SlotGeometryProbe,
    evaluate_capacity_predicate,
    load_style_registry,
)


class Notice(StrEnum):
    LOW_CHIMNEY = "low_chimney"
    CAPACITY = "decor_capacity"


class StackContext(BaseModel):
    """Расстояние и высота относятся к сплошному выступу, при его отсутствии оба нули."""

    model_config = FROZEN_CONFIG
    stove_heating: bool
    combined_roof: bool
    distance_m: float = Field(ge=0)
    projection_height_m: float = Field(ge=0)


def check_roof_stacks(
    roof_kind: RoofKind,
    stacks: Sequence[RoofStackRecord],
    applicability: Mapping[str, StackContext],
) -> tuple[SheetWarning, ...]:
    warnings = []
    limit = FLAT_ROOF_MIN_CHIMNEY_M
    threshold = f"{limit:.1f}".replace(".", ",")
    for stack in stacks:
        if roof_kind is RoofKind.FLAT and stack.kind is RoofStackKind.CHIMNEY:
            context = applicability[stack.stack_id]
            if (
                context.stove_heating
                and context.combined_roof
                and context.distance_m >= context.projection_height_m
                and stack.height_above_roof_m < limit
            ):
                message = (
                    f"{stack.stack_id} — {stack.height_above_roof_m:g} м, "
                    f"минимум {threshold} м по СП 7.13130.2013 п. 5.10"
                )
                warnings.append(SheetWarning(code=Notice.LOW_CHIMNEY, message=message))
    return tuple(warnings)


class InstanceProbe(BaseModel):
    """instance_id равен SheetItemRecord.item_id, item_id — номер в каталоге."""

    model_config = FROZEN_CONFIG
    instance_id: str
    item_id: CatalogItemId
    opening_id: str
    slot: SlotGeometryProbe


def apply_capacity_predicates(
    sheet: FacadeSheet, plan: PlanIR, probes: Sequence[InstanceProbe]
) -> FacadeSheet:
    if plan.mode is PlanMode.BLANK_CUBE:
        return sheet
    catalog = {c.item_id: c for c in load_style_registry().items}
    holes = {o.opening_id: o for o in plan.openings}
    ids = [i.item_id for i in sheet.items]
    pending = set(ids)
    reasons = {}
    for probe in probes:
        key = probe.instance_id
        item = catalog[probe.item_id]
        if (
            key not in pending
            or ids.count(key) != 1
            or probe.opening_id not in holes
            or item.scope is not CatalogItemScope.OPENING
        ):
            raise ValueError(f"Некорректная привязка декора {key}")
        pending.remove(key)
        hole = holes[probe.opening_id]
        if (hole.width_m, hole.sill_m) != (probe.slot.span_width_m, probe.slot.sill_height_m):
            raise ValueError(f"Проба не соответствует проёму {hole.opening_id}")
        fits, reason = evaluate_capacity_predicate(item.geometry_predicate_id, probe.slot)
        if not fits:
            reasons[key] = f"{key} / {hole.opening_id} — {reason}"
    return _remove(sheet, reasons)


def _remove(sheet: FacadeSheet, reasons: dict[str, str]) -> FacadeSheet:
    alerts = tuple(SheetWarning(code=Notice.CAPACITY, message=m) for m in reasons.values())
    return sheet.model_copy(
        update={
            "items": tuple(i for i in sheet.items if i.item_id not in reasons),
            "warnings": sheet.warnings + alerts,
            "removed_decor_reasons": sheet.removed_decor_reasons + tuple(reasons.values()),
        }
    )
