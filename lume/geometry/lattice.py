"""Детерминированная решётка и декодирование по связям слотов с кандидатами."""

import hashlib
from collections.abc import Sequence

from pydantic import Field, TypeAdapter

from lume.contracts import (
    CandidateLattice,
    CandidateSlot,
    HouseSpec,
    OpeningCandidate,
    OpeningShape,
    PlanIR,
    PlanOpening,
    RoofKind,
    SceneIR,
    WallRhythm,
    cap_candidate_pool,
)
from lume.contracts.style_palettes import get_style_rule
from lume.geometry.axes import GridOptions, SlotFrame, WallGrid, sparse_positions, wall_positions
from lume.geometry.scene import SceneBuild
from lume.geometry.terrain import GeometryModel, WallAxis


class ExactSize(GeometryModel):
    width_m: float = Field(gt=0)
    height_m: float = Field(gt=0)
    shape: OpeningShape = OpeningShape.RECTANGULAR


class LatticeOptions(GridOptions):
    fixed_shapes: dict[str, OpeningShape] = Field(default_factory=dict)
    shapes: tuple[OpeningShape, ...] = ()
    cap: int = Field(default=32, ge=1)
    exact_sizes: tuple[ExactSize, ...] = ()
    width_m: float = Field(default=1.2, gt=0)
    corner_margin_m: float = Field(default=0, ge=0)


class Placement(GeometryModel):
    slot_id: str
    candidate_id: str


class LatticeBuild(GeometryModel):
    lattice: CandidateLattice
    slot_frames: tuple[SlotFrame, ...]
    fixed_openings: tuple[Placement, ...]
    rhythms: tuple[WallRhythm, ...]


def _candidate(size: ExactSize, mandatory: bool) -> OpeningCandidate:
    digest = hashlib.sha256(size.model_dump_json().encode()).hexdigest()
    return OpeningCandidate(
        candidate_id=digest,
        shape=size.shape,
        width_m=size.width_m,
        height_m=size.height_m,
        is_mandatory=mandatory,
    )


def _optional(
    width: float, height: float, shapes: tuple[OpeningShape, ...]
) -> tuple[OpeningCandidate, ...]:
    return tuple(
        _candidate(
            ExactSize(
                shape=shape,
                width_m=width,
                height_m=width if shape is OpeningShape.ROUND else height,
            ),
            False,
        )
        for shape in shapes
    )


def _pool(
    options: LatticeOptions, frame: SlotFrame, source: PlanOpening | None, length: float
) -> tuple[CandidateSlot, Placement | None]:
    required = {_candidate(size, True) for size in options.exact_sizes}
    link = None
    if source:
        shapes = options.fixed_shapes
        shape = (
            shapes[source.opening_id] if source.opening_id in shapes else OpeningShape.RECTANGULAR
        )
        size = ExactSize(width_m=source.width_m, height_m=source.height_m, shape=shape)
        exact = _candidate(size, True)
        required.add(exact)
        link = Placement(slot_id=frame.slot_id, candidate_id=exact.candidate_id)
    items = sorted(required, key=lambda c: c.candidate_id)
    keys = {item.candidate_id for item in items}
    clearance = min(frame.center_m, length - frame.center_m)
    width = min(options.width_m, 2 * (clearance - options.corner_margin_m))
    if len(items) < options.cap and width > 0:
        optional = _optional(width, options.head_m - options.sill_m, options.shapes)
        items.extend(c for c in optional if c.candidate_id not in keys)
    slot = CandidateSlot(slot_id=frame.slot_id, candidates=cap_candidate_pool(items, options.cap))
    return slot, link


def _by_wall(plan: PlanIR) -> dict[str, list[PlanOpening]]:
    fixed: dict[str, list[PlanOpening]] = {w.wall_id: [] for w in plan.walls}
    if len({o.opening_id for o in plan.openings}) != len(plan.openings):
        raise ValueError("Повтор ID проёма плана")
    for opening in sorted(plan.openings, key=lambda o: o.opening_id):
        if opening.wall_id not in fixed:
            raise ValueError(f"Нет стены проёма {opening.opening_id}")
        fixed[opening.wall_id].append(opening)
    return fixed


def _grids(
    plan: PlanIR, scene: SceneIR | SceneBuild, spec: HouseSpec, options: LatticeOptions
) -> list[WallGrid]:
    wings = {w.wing_id: w for w in plan.wings}
    if isinstance(scene, SceneBuild):
        attics = {r.wing_id: r.has_attic for r in scene.roofs}
    else:
        attics = {k: w.has_attic and scene.roof_kind is not RoofKind.FLAT for k, w in wings.items()}
    area = sum(w.start.x * w.end.y - w.start.y * w.end.x for w in plan.walls)
    return [
        WallGrid(
            axis=WallAxis.along(wall),
            wing=wings[wall.wing_id],
            orientation=1 if area >= 0 else -1,
            attic=spec.has_attic and attics[wall.wing_id],
            options=options,
        )
        for wall in sorted(plan.walls, key=lambda w: w.wall_id)
    ]


# Канонический порядок полей задают модели. Стены и источники отсортированы по ID,
# затем этаж и ось, в пулах сначала обязательные по ID, затем предпочтения профиля.
_LATTICE_DATA = TypeAdapter(
    tuple[
        list[CandidateSlot],
        list[SlotFrame],
        list[Placement],
        list[WallRhythm],
    ]
)


DEFAULT_LATTICE = LatticeOptions()


def build_candidate_lattice(
    plan: PlanIR,
    scene: SceneIR | SceneBuild,
    spec: HouseSpec,
    options: LatticeOptions = DEFAULT_LATTICE,
    *,
    axes: dict[tuple[str, int], tuple[float, ...]] | None = None,
) -> LatticeBuild:
    """Для классификации по реальным скатам каждого крыла передавайте полный SceneBuild."""
    rule = get_style_rule(spec.style_profile_id)
    order = (*rule.preferred_window_shapes, rule.accent_window_shape, *OpeningShape)
    options = options.model_copy(update={"shapes": options.shapes or tuple(dict.fromkeys(order))})
    fixed = _by_wall(plan)
    slots, frames, links, rhythms = [], [], [], []
    grids = _grids(plan, scene, spec, options)
    if axes is not None and set(axes) != {
        (g.axis.wall.wall_id, level)
        for g in grids
        for level in range(1, g.wing.full_storeys + int(g.attic) + 1)
    }:
        raise ValueError("Нужен ряд для каждой стены и этажа")
    for grid in grids:
        openings = fixed[grid.axis.wall.wall_id]
        rhythm, positions = (
            wall_positions(grid, openings)
            if axes is None
            else sparse_positions(grid, openings, axes)
        )
        rhythms.append(rhythm)
        for frame, source in positions:
            slot, link = _pool(options, frame, source, grid.axis.length)
            slots.append(slot)
            frames.append(frame)
            if link:
                links.append(link)
    data = _LATTICE_DATA.dump_json((slots, frames, links, rhythms))
    digest = hashlib.sha256(data).hexdigest()
    return LatticeBuild(
        lattice=CandidateLattice(slots=tuple(slots), lattice_hash=digest),
        slot_frames=tuple(frames),
        fixed_openings=tuple(links),
        rhythms=tuple(rhythms),
    )


def _decode(frame: SlotFrame, item: OpeningCandidate) -> PlanOpening:
    return PlanOpening(
        opening_id=frame.opening_id,
        wall_id=frame.wall_id,
        offset_m=frame.center_m - item.width_m / 2,
        width_m=item.width_m,
        height_m=item.height_m,
        sill_m=frame.sill_m,
        is_main_entrance=frame.is_main_entrance,
    )


def decode_openings(
    lattice: LatticeBuild, placements: Sequence[Placement]
) -> tuple[PlanOpening, ...]:
    """Декодировать только выбранные пары в порядке размещений."""
    frames = {f.slot_id: f for f in lattice.slot_frames}
    candidates = {
        (s.slot_id, c.candidate_id): c for s in lattice.lattice.slots for c in s.candidates
    }
    if len({p.slot_id for p in placements}) != len(placements):
        raise ValueError("Повтор слота при декодировании")
    pairs = [(p.slot_id, p.candidate_id) for p in placements]
    unknown = [pair for pair in pairs if pair not in candidates or pair[0] not in frames]
    if unknown:
        raise ValueError(f"Неизвестные пары {unknown}")
    return tuple(_decode(frames[pair[0]], candidates[pair]) for pair in pairs)
