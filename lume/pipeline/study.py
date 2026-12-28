"""Сборка графа до чтения целевых окон, затем проекция разметки на его домены."""

from math import isfinite

from lume import compiler, contracts, data, geometry
from lume.pipeline.generation import Lighting
from lume.pipeline.physics import _trace, ray_table


def sensor_grid(grid, offset_m=0.002):
    """Только точки старта лучей. Оболочка округлена до мм, проёмы остаются точными."""
    frames = tuple(
        f.model_copy(
            update=dict(
                point_m=tuple(v + n * offset_m for v, n in zip(f.point_m, f.normal, strict=True))
            )
        )
        for f in grid.slot_frames
    )
    return grid.model_copy(update=dict(slot_frames=frames))


def floor_rooms(plan, levels):
    """Для планов без перегородок одна условная жилая комната на этаж."""
    return tuple(
        contracts.RoomNode(
            room_id=f"floor-{level}",
            role=contracts.RoomRole.LIVING,
            storey_index=level,
            in_attic=False,
            wall_ids=tuple(w.wall_id for w in plan.walls),
            privacy_budget=0,
        )
        for level in range(1, levels + 1)
    )


def compile_plan(plan, spec, site, *, offset_m=0.002, axes=None, sizes_m=None):
    light = Lighting(azimuths=4, elevations=3)
    shell = geometry.build_scene(plan, site, spec)
    if sizes_m is None:
        sizes_m = tuple((w, 1.2) for w in (0.6, 1, 1.4, 2))
    sizes = tuple(geometry.ExactSize(width_m=w, height_m=h) for w, h in sizes_m)
    options = geometry.LatticeOptions(
        spacing_m=3.6, exact_sizes=sizes, cap=len(sizes) + 1, fill_entry_wall=True
    )
    grid = geometry.build_candidate_lattice(plan, shell, spec, options, axes=axes)
    measured = _trace(site, shell, sensor_grid(grid, offset_m), light)
    table = ray_table(measured, light)
    rooms = floor_rooms(plan, spec.full_storeys)
    empty = {f.slot_id: frozenset() for f in grid.slot_frames}
    ctx = compiler.CompileContext(
        plan,
        shell,
        grid,
        table,
        contracts.RoomGraph(rooms=rooms, adjacencies=()),
        spec,
        site.provenance,
        {r.room_id: light.threshold_ulx for r in rooms},
        empty,
        empty,
    )
    return compiler.compile_constraints(ctx)


def project(compiled, windows, *, fit_height=False):
    target = {key: n - 1 for key, n in compiled.domains.items()}
    for key, slot in compiled.slots.items():
        frame = slot.frame
        refs = [
            o for o in windows if o.wall_id == frame.wall_id and abs(o.sill_m - frame.sill_m) < 1.5
        ]
        nearest = min(
            refs, key=lambda o: abs(o.offset_m + o.width_m / 2 - frame.center_m), default=None
        )
        width = nearest.width_m if nearest else 0.6
        valid = [i for i, ok in enumerate(slot.allowed) if ok and not slot.blocked[i]]
        if not valid:
            raise data.UncertifiedCase(f"Пустой домен {key}")
        height = nearest.height_m if nearest and fit_height else None
        target[key] = min(
            valid,
            key=lambda i: (
                abs(slot.pool[i].width_m - width)
                + (abs(slot.pool[i].height_m - height) if height is not None else 0)
            ),
        )
    for wing, values in compiled.horizons.items():
        rises = [
            s.rise(target[k])
            for k, s in compiled.slots.items()
            if s.frame.wing_id == wing and s.fixed is None
        ]
        target[wing] = values.index(min(rises)) if rises else 0
    if not isfinite(compiled.problem.log_potential(3, target)):
        raise data.UncertifiedCase("Недопустимая проекция")
    return target
