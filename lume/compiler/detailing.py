"""Сборка деталей на том же декодированном плане, что и у листа."""

from collections.abc import Mapping

from lume import contracts, geometry
from lume.compiler.fixtures import fixtures
from lume.compiler.graph import Compilation
from lume.compiler.joinery import joinery
from lume.compiler.layout import Recipe, SheetOptions, Wall, finish, wall_capacity
from lume.compiler.ornament import blocked_corners, ornament, prepare
from lume.compiler.volumes import attachments, balconies, garden, rooftop, stacks
from lume.contracts import FacadeDetailPlan
from lume.geometry.terrain import WallAxis


def _plan(compiled: Compilation, path: Mapping[str, int]) -> contracts.PlanIR:
    choices = tuple(
        geometry.Placement(slot_id=k, candidate_id=s.pool[path[k]].candidate_id)
        for k, s in compiled.slots.items()
    )
    openings = geometry.decode_openings(compiled.context.lattice, choices)
    # У фиксированных окон проверка 1e-8 пройдена на входе. Исключаем ошибку
    # (offset + width/2) - width/2 и сохраняем исходное значение вплоть до бита.
    exact = tuple(
        s.fixed if s.fixed is not None else o
        for s, o in zip(compiled.slots.values(), openings, strict=True)
    )
    return compiled.context.plan.model_copy(update={"openings": exact})


def _assemble(recipe, walls, pipes):
    rule = recipe.rule
    return FacadeDetailPlan(
        house_id=recipe.spec.house_id,
        style_profile_id=rule.profile_id,
        style_label=rule.label,
        roof_material=rule.roof_material,
        roof_color=rule.roof_color,
        drain_color=recipe.drain_color(),
        plinth_material=rule.plinth_material,
        plinth_color=rule.plinth_color,
        finish_zones=tuple(z for w in walls for z in w.zones),
        opening_details=tuple(d for w in walls for d in w.details),
        decor_placements=tuple(p for w in walls for p in w.decor),
        attached_volumes=tuple(v for w in walls for v in w.volumes),
        roof_stacks_3d=pipes,
        removed_decor=tuple(recipe.removed),
    )


def layout(compiled, path, options):
    plan = _plan(compiled, path)
    ctx = compiled.context
    recipe = Recipe(ctx.spec, options)
    shapes = {s.frame.opening_id: s.pool[path[k]].shape for k, s in compiled.slots.items()}
    walls = _walls(recipe, ctx, plan)
    blocked = blocked_corners(walls)
    pipes = stacks(ctx, recipe)
    for w in walls:
        finish(w)
        wall_capacity(w)
        prepare(w)
        joinery(w, shapes)
    for w in walls:
        attachments(w, pipes)
    balconies(walls)
    garden(walls)
    for w in walls:
        fixtures(w)
        ornament(w, blocked)
    for wing in plan.wings:
        candidates = [w for w in walls if w.wing == wing]
        rooftop(max(candidates, key=lambda w: w.width), pipes)
    return plan, _assemble(recipe, walls, pipes), recipe.items()


def _walls(recipe, ctx, plan):
    return [
        Wall(
            recipe,
            ctx,
            WallAxis.along(axis),
            tuple(o for o in plan.openings if o.wall_id == axis.wall_id),
        )
        for axis in plan.walls
    ]


def compile_facade_details(
    compiled: Compilation, path: Mapping[str, int], options: SheetOptions
) -> FacadeDetailPlan:
    return layout(compiled, path, options)[1]
