"""Сверка происхождения и физики учебных домов. Метки задаёт проверенный путь."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from math import inf

from lume import compiler, contracts, data, inference, metrics_core, model
from lume.contracts.style_palettes import get_style_rule
from lume.data.study import SOURCE, Layout, read_layouts
from lume.model.condition import BoundProvider
from lume.pipeline.study import compile_plan, project


@dataclass(frozen=True, slots=True)
class House:
    compiled: compiler.Compilation
    condition: model.ModelCondition
    target: dict[str, int]


type Houses = tuple[House, ...]


def _choice(slot, preferences):
    valid = [i for i, ok in enumerate(slot.allowed) if ok and not slot.blocked[i]]
    if not valid:
        raise data.UncertifiedCase(f"Нет допустимой формы для {slot.frame.slot_id}")
    return next(
        (i for shape in preferences for i in valid if slot.pool[i].shape is shape), valid[0]
    )


class _StyleTeacher(BoundProvider):
    """Фиксированные проёмы сохраняются. Ритм и горизонт берём из исходного плана."""

    def __init__(self, condition: model.ModelCondition, compiled: compiler.Compilation):
        super().__init__(condition)
        rule = get_style_rule(compiled.context.spec.style_profile_id)
        self.scores = {}
        for key, size in condition.domains.items():
            index = 0
            if key in compiled.slots and compiled.slots[key].fixed is None:
                index = _choice(compiled.slots[key], rule.preferred_window_shapes)
            self.scores[key] = tuple(0.0 if i == index else -inf for i in range(size))

    def score_step(self, _assignments: Mapping[str, int]) -> dict[str, tuple[float, ...]]:
        return self.scores.copy()


def _context(case: data.SyntheticCase) -> compiler.CompileContext:
    inputs = case.inputs
    # В синтетике нет внутренних перегородок и внешних наблюдателей.
    rooms = tuple(
        contracts.RoomNode(
            room_id=f"floor-{level}",
            role=contracts.RoomRole.LIVING,
            storey_index=level,
            in_attic=False,
            wall_ids=tuple(w.wall_id for w in inputs.plan.walls),
            privacy_budget=0,
        )
        for level in range(1, case.recipe.full_storeys + 1)
    )
    empty: dict[str, frozenset[str]] = {f.slot_id: frozenset() for f in case.grid.slot_frames}
    return compiler.CompileContext(
        inputs.plan,
        case.shell,
        case.grid,
        case.table,
        contracts.RoomGraph(rooms=rooms, adjacencies=()),
        inputs.spec,
        inputs.site.provenance,
        {r.room_id: case.recipe.threshold_ulx for r in rooms},
        empty,
        empty,
    )


def layout_house(item: Layout) -> House:
    compiled = compile_plan(item.plan, item.spec, item.site)
    grid = compiled.context.lattice
    condition = model.build_condition(
        compiled.graph, grid.lattice, compiled.domains, grid.fixed_openings
    )
    return House(compiled, condition, project(compiled, item.windows))


def _house(row: data.LoadedRecord) -> House:
    source = row.inputs
    seed = source.seed
    if source.spec.house_id.startswith("rich-"):
        rich = data.synthesize_rich_house(
            seed,
            contracts.make_rng(seed),
            metrics_core.total_flux_ulx,
            data.RichHouseOptions(recipe=source.recipe),
        )
        if rich.case.inputs != source or rich.case.certificates.z_minus <= 0:
            raise data.UncertifiedCase("Не воспроизводится расширенный пример")
        plan = source.plan
        entry = tuple(o for o in plan.openings if o.is_main_entrance)
        windows = tuple(
            o
            for o in plan.openings
            if not o.is_main_entrance and o.opening_id not in rich.door_kinds
        )
        blank = plan.model_copy(update=dict(openings=entry, mode=contracts.PlanMode.BLANK_CUBE))
        return layout_house(
            Layout(plan=blank, spec=source.spec, site=source.site, windows=windows, seed=seed)
        )
    case = data.synthesize_case(
        seed, contracts.make_rng(seed), metrics_core.total_flux_ulx, source.recipe
    )
    if case.inputs != source or case.certificates.z_minus <= 0:
        raise data.UncertifiedCase("Пример не воспроизводится по рецепту и семени")
    compiled = compiler.compile_constraints(_context(case))
    condition = model.build_condition(
        compiled.graph, case.grid.lattice, compiled.domains, case.grid.fixed_openings
    )
    outcome = inference.search_trajectories(
        _StyleTeacher(condition, compiled),
        contracts.make_rng(seed),
        inference.SMCOptions(1, seed),
        compiled.problem,
    )
    batch = outcome.batch
    if batch is None or outcome.certificates.z_minus <= 0 or batch.log_weights[0] == -inf:
        raise data.UncertifiedCase("Не получена допустимая траектория учителя")
    compiler.compile_solution(compiled, outcome)
    return House(compiled, condition, batch.trajectories[0])


def prepare(records: Iterable[data.Record]) -> tuple[Houses, Houses]:
    batch = tuple(records)
    if any(r.split is not data.Split.TRAIN and r.split is not data.Split.VAL for r in batch):
        raise PermissionError("Для обучения доступны только TRAIN и VAL")
    if any(r.pin.source_id == SOURCE for r in batch):
        layouts = read_layouts(batch, training_only=False)
        if not any(r.split is data.Split.TRAIN for r in batch):
            raise ValueError("Пустой TRAIN")

        def group(split):
            return tuple(
                layout_house(item)
                for r, item in zip(batch, layouts, strict=True)
                if r.split is split
            )

        return group(data.Split.TRAIN), group(data.Split.VAL)
    # VALIDATE проверяет заголовки всей партии раньше первого чтения.
    loaded = data.load_records(batch, data.Purpose.VALIDATE)
    training = tuple(row for row in loaded if row.split is data.Split.TRAIN)
    if not training or len({r.manifest.plan_sha256 for r in loaded}) != len(loaded):
        raise ValueError("Нужны уникальные дома и непустой TRAIN")
    validation = tuple(row for row in loaded if row.split is data.Split.VAL)
    return tuple(map(_house, training)), tuple(map(_house, validation))
