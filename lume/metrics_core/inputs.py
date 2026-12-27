"""Данные листа и независимые условия сравнения."""

from dataclasses import dataclass

from lume import contracts

from .layout import Layout, WindowSample
from .score import RoomTarget

type Signature = frozenset[tuple[object, ...]]


@dataclass(frozen=True, slots=True, kw_only=True)
class MetricsEvaluationInput:
    """plan содержит результат. reference_plan хранит исходные привязки режима 2."""

    plan: contracts.PlanIR
    sheet: contracts.FacadeSheet
    spec: contracts.HouseSpec
    details: contracts.FacadeDetailPlan
    reference_plan: contracts.PlanIR | None = None
    requested_roof: contracts.RoofKind | None = None
    samples: Layout = ()
    rays: contracts.RayTable | None = None
    targets: tuple[RoomTarget, ...] = ()
    portfolio: tuple[contracts.PlanIR, ...] = ()
    train_signatures: tuple[Signature, ...] = ()

    def pitch(self, wall_id: str) -> float:
        wing = next(w.wing_id for w in self.plan.walls if w.wall_id == wall_id)
        part = next(p for p in self.plan.wings if p.wing_id == wing)
        return part.eave_height_m / part.full_storeys

    def level(self, opening: contracts.PlanOpening) -> int:
        return next(
            (s.storey for s in self.samples if s.opening.opening_id == opening.opening_id),
            max(1, int(opening.sill_m / self.pitch(opening.wall_id)) + 1),
        )

    def windows(self) -> Layout:
        doors = {d.opening_id for d in self.details.opening_details if d.is_door}
        return tuple(
            WindowSample(o.opening_id, o, self.level(o), frozenset(), frozenset())
            for o in self.plan.openings
            if not o.is_main_entrance and o.opening_id not in doors
        )
