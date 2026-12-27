"""Жёсткие адресные размеры и маска предыдущего листа до трассировки и ДП."""

import hashlib

from lume import contracts, geometry, ingest, intent

from .generation import GenerationRequest, Inpainting


class InpaintingError(ValueError):
    """Маска не соответствует текущей решётке или листу."""


def _reference(
    mask: Inpainting, grid: geometry.LatticeBuild
) -> dict[str, tuple[contracts.PlanOpening, str]]:
    plan, sheet = mask.reference.plan, mask.reference.sheet
    frames = grid.slot_frames
    if (
        plan is None
        or sheet is None
        or mask.reference.result.search_status is not contracts.SearchStatus.COMPLETED
        or not mask.slots <= {f.slot_id for f in frames}
        or not mask.walls <= {f.wall_id for f in frames}
    ):
        raise InpaintingError("Неизвестная стена, слот или незавершённый исходный лист")
    labels = {item.item_id: item.label for item in sheet.items}
    openings = {o.opening_id: o for o in plan.openings}
    old = {o.opening_id for o in plan.openings if o.wall_id in mask.walls}
    new = {f.opening_id for f in frames if f.wall_id in mask.walls}
    wanted = {
        f.slot_id: f.opening_id
        for f in frames
        if f.wall_id in mask.walls or f.slot_id in mask.slots
    }
    if old != new or not set(wanted.values()) <= openings.keys() & labels.keys():
        raise InpaintingError("Изменился состав проёмов замороженной области")
    return {key: (openings[op], labels[op]) for key, op in wanted.items()}


def _freeze(
    frame: geometry.SlotFrame,
    slot: contracts.CandidateSlot,
    original: tuple[contracts.PlanOpening, str],
) -> contracts.CandidateSlot:
    opening, shape = original
    matches = tuple(
        c
        for c in slot.candidates
        if c.shape.value == shape
        and c.width_m == opening.width_m
        and c.height_m == opening.height_m
    )
    if (
        len(matches) != 1
        or frame.wall_id != opening.wall_id
        or frame.sill_m != opening.sill_m
        or frame.center_m != opening.offset_m + opening.width_m / 2
        or frame.is_main_entrance != opening.is_main_entrance
    ):
        raise InpaintingError(f"Замороженный проём изменился: {frame.slot_id}")
    return contracts.CandidateSlot(slot_id=slot.slot_id, candidates=matches)


def _targets(
    source: ingest.PlanInput, frames: tuple[geometry.SlotFrame, ...], clause: intent.BoundClause
) -> set[str]:
    floors = {w.wing_id: w.full_storeys for w in source.plan.wings}
    rooms = {r.room_id: r for r in source.room_graph.rooms}
    return {
        f.slot_id
        for t in clause.targets
        for f in frames
        if f.wall_id == t.wall_id
        and f.opening_id not in source.door_opening_ids
        and (
            t.room_id is None
            or (rooms[t.room_id].in_attic and f.storey > floors[f.wing_id])
            or (not rooms[t.room_id].in_attic and rooms[t.room_id].storey_index == f.storey)
        )
    }


def _sizes(
    source: ingest.PlanInput, grid: geometry.LatticeBuild, resolved: intent.ResolvedIntent
) -> dict[str, geometry.ExactSize] | intent.IntentRefusal:
    sizes = {}
    for clause in resolved.clauses:
        matches = _targets(source, grid.slot_frames, clause)
        # В домене компилятора нет действия «пусто». Не выпускать окно вопреки запрету.
        if (clause.action is intent.Action.FORBID and matches) or (
            clause.action is intent.Action.REQUIRE and clause.targets and not matches
        ):
            return intent.IntentRefusal(reason=intent.Reason.CONFLICT, fields=("clauses",))
        if clause.size is not None:
            exact = geometry.ExactSize(**clause.size.model_dump())
            sizes.update(dict.fromkeys(matches, exact))
    return sizes


def _resize(slot: contracts.CandidateSlot, size: geometry.ExactSize) -> contracts.CandidateSlot:
    # Идентификатор совпадает с каноническим идентификатором ExactSize в geometry.
    item = contracts.OpeningCandidate(
        candidate_id=hashlib.sha256(size.model_dump_json().encode()).hexdigest(),
        is_mandatory=True,
        **size.model_dump(),
    )
    return contracts.CandidateSlot(slot_id=slot.slot_id, candidates=(item,))


def _restrict(
    grid: geometry.LatticeBuild,
    sizes: dict[str, geometry.ExactSize],
    mask: Inpainting | None,
) -> geometry.LatticeBuild:
    frozen = _reference(mask, grid) if mask is not None else {}
    slots = []
    fixed = {p.slot_id for p in grid.fixed_openings}
    for slot, frame in zip(grid.lattice.slots, grid.slot_frames, strict=True):
        key = slot.slot_id
        if key in sizes and key not in fixed:
            slot = _resize(slot, sizes[key])
        if key in frozen:
            slot = _freeze(frame, slot, frozen[key])
        slots.append(slot)
    # Исходный хеш включает кадры, ритмы и фиксированные связи. Подписываем и сужение.
    lattice = grid.lattice.model_copy(update={"slots": tuple(slots)})
    digest = hashlib.sha256(lattice.model_dump_json().encode()).hexdigest()
    return grid.model_copy(update={"lattice": lattice.model_copy(update={"lattice_hash": digest})})


def build_domains(
    request: GenerationRequest,
    source: ingest.PlanInput,
    scene: geometry.SceneBuild,
    resolved: intent.ResolvedIntent,
) -> geometry.LatticeBuild | intent.IntentRefusal:
    grid = geometry.build_candidate_lattice(source.plan, scene, resolved.spec, request.lattice)
    sizes = _sizes(source, grid, resolved)
    if isinstance(sizes, intent.IntentRefusal):
        return sizes
    return _restrict(grid, sizes, request.mask) if sizes or request.mask is not None else grid
