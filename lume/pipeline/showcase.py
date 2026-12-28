"""Сертифицированные дома для витрины. Все виды используют один итоговый план."""

from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import lru_cache
from hashlib import sha256
from math import atan2, degrees, hypot, sumprod
from pathlib import Path

from defusedxml import ElementTree
from pydantic import BaseModel

from lume import cad, compiler, contracts, data, geometry, inference, metrics_core, model
from lume.cad import drawing, mesh, site
from lume.cad.model import Lighting, elevations
from lume.cad.palette import rgb
from lume.cad.solids import solids
from lume.contracts.base import FROZEN_CONFIG
from lume.contracts.style_palettes import get_style_rule
from lume.geometry.lattice import _LATTICE_DATA

from .run import roof_triangles
from .selection import select_portfolio


class ElementPassport(BaseModel):
    model_config = FROZEN_CONFIG
    node_id: str
    category: str
    label: str
    material: str
    oklch_text: str
    hex_color: str
    style_evidence: str
    catalog_item_id: int | None = None
    flux_ulx: int | None = None


class ShowcaseHouse(BaseModel):
    model_config = FROZEN_CONFIG
    house_id: str
    seed: int
    style_profile_id: int
    style_label: str
    contour_shape: contracts.ContourShape
    roof_kind: contracts.RoofKind
    full_storeys: int
    has_attic: bool
    terrain_mode: contracts.TerrainMode
    parcel_shape: contracts.ParcelShapeKind
    yard_priority: contracts.YardPriority
    rich_case: data.RichSyntheticCase
    plan: contracts.PlanIR
    sheet: contracts.FacadeSheet
    details: contracts.FacadeDetailPlan
    result: contracts.GenerationResult
    z_plus_mask: float
    metrics: metrics_core.FiveGroupMetricsReport
    passports: dict[str, ElementPassport]


def _recipe(profile: int) -> data.Recipe:
    rule = get_style_rule(profile)
    roofs = {
        3: contracts.RoofKind.SHED,
        9: contracts.RoofKind.HALF_HIP,
        12: contracts.RoofKind.MANSARD,
    }
    roof = roofs[profile] if profile in roofs else rule.preferred_roofs[0]
    shapes = {
        2: data.Template.U,
        5: data.Template.BAY,
        6: data.Template.EXTENSION,
        11: data.Template.T,
        19: data.Template.T,
        20: data.Template.L,
    }
    template = shapes[profile] if profile in shapes else data.Template.RECTANGLE
    return data.Recipe(
        style_profile_id=profile,
        template=template,
        roof=roof,
        full_storeys=2 if profile in (2, 6, 9, 13, 15, 16, 20, 21, 23, 24) else 1,
        has_attic=profile in (4, 8, 12, 17),
    )


def _options(profile: int) -> data.RichHouseOptions:
    priorities = tuple(
        p for p in contracts.YardPriority if p is not contracts.YardPriority.BALANCED
    )
    return data.RichHouseOptions(
        recipe=_recipe(profile),
        priority=priorities[(profile - 1) % len(priorities)],
        parcel_shape=tuple(contracts.ParcelShapeKind)[
            (profile - 1) % len(contracts.ParcelShapeKind)
        ],
        terrain_mode=tuple(contracts.TerrainMode)[(profile - 1) % len(contracts.TerrainMode)],
    )


def _grid(grid: geometry.LatticeBuild) -> geometry.LatticeBuild:
    # Каждый слот обязателен. На уже заполненных стенах дополнительные оси
    # пересекают исходные окна. На остальных сохраняем первую ось с её пулом.
    ids = {p.slot_id for p in grid.fixed_openings}
    walls = {f.wall_id for f in grid.slot_frames if f.slot_id in ids}
    for frame in grid.slot_frames:
        if frame.wall_id not in walls:
            ids.add(frame.slot_id)
            walls.add(frame.wall_id)
    frames = [f for f in grid.slot_frames if f.slot_id in ids]
    slots = [s for s in grid.lattice.slots if s.slot_id in ids]
    payload = _LATTICE_DATA.dump_json(
        (slots, frames, list(grid.fixed_openings), list(grid.rhythms))
    )
    lattice = contracts.CandidateLattice(
        slots=tuple(slots), lattice_hash=sha256(payload).hexdigest()
    )
    return grid.model_copy(update=dict(lattice=lattice, slot_frames=tuple(frames)))


def _compile(rich: data.RichSyntheticCase) -> compiler.Compilation:
    case = rich.case
    source = case.inputs
    grid = _grid(case.grid)
    empty = {f.slot_id: frozenset() for f in grid.slot_frames}
    entries = tuple(e for e in case.table.entries if e.slot_id in empty)
    context = compiler.CompileContext(
        source.plan,
        case.shell,
        grid,
        case.table.model_copy(update=dict(entries=entries)),
        rich.rooms,
        source.spec,
        source.site.provenance,
        {r.room_id: case.recipe.threshold_ulx for r in rich.rooms.rooms},
        empty,
        empty,
    )
    return compiler.compile_constraints(context)


def _solve(rich, compiled, *, house_number: int | None = None):
    seed = rich.case.inputs.seed
    lattice_build = compiled.context.lattice
    prior = model.AnalyticPrior(
        model.build_condition(
            graph=compiled.graph,
            lattice=lattice_build.lattice,
            domains=compiled.domains,
            fixed_openings=lattice_build.fixed_openings,
        )
    )
    smc = inference.SMCOptions(particles=1, seed=seed)
    outcome = inference.search_trajectories(prior, contracts.make_rng(seed), smc, compiled.problem)
    options = compiler.SheetOptions(
        roof_stacks=rich.roof_stacks,
        stack_bases=rich.stack_bases,
        door_kinds=rich.door_kinds,
        entry_equipment=True,
        house_number=house_number,
    )
    selected = select_portfolio(compiled, outcome, 1, options)
    if not selected:
        raise data.UncertifiedCase(f"{rich.case.inputs.spec.house_id}: {outcome.status}")
    return selected[0][1]


def _metrics(compiled, solution):
    ctx = compiled.context
    samples = tuple(
        metrics_core.WindowSample(k, op, s.frame.storey, ctx.observers[k], ctx.views[k])
        for (k, s), op in zip(compiled.slots.items(), solution.plan.openings, strict=True)
    )
    evaluation = metrics_core.MetricsEvaluationInput(
        plan=solution.plan,
        sheet=solution.sheet,
        spec=ctx.spec,
        details=solution.details,
        reference_plan=ctx.plan,
        requested_roof=ctx.scene.scene.roof_kind,
        samples=samples,
        rays=ctx.rays,
        targets=compiled.targets,
    )
    return metrics_core.evaluate_five_metric_groups(evaluation)


def canonical_seed(profile_id: int) -> int:
    # Эркер с круглыми окнами и фахверк с гаражом.
    seeds = {5: 25, 9: 28}
    return seeds[profile_id] if profile_id in seeds else profile_id


@dataclass(frozen=True)
class CertifiedHouse:
    rich: data.RichSyntheticCase
    compiled: compiler.Compilation
    solution: compiler.Solution

    def mesh(self, mode: Lighting) -> bytes:
        _, _, parts = _scene(self.rich, self.solution, mode)
        return mesh.glb(parts)

    def project(self) -> ShowcaseHouse:
        return _snapshot(self.rich, self.compiled, self.solution)


def certify(
    seed: int, options: data.RichHouseOptions, *, house_number: int | None = None
) -> CertifiedHouse:
    rich = data.synthesize_rich_house(
        seed, contracts.make_rng(seed), metrics_core.total_flux_ulx, options
    )
    compiled = _compile(rich)
    return CertifiedHouse(rich, compiled, _solve(rich, compiled, house_number=house_number))


@lru_cache(maxsize=32)
def _cached_house(profile_id: int, seed: int | None, _solver: object) -> ShowcaseHouse:
    value = canonical_seed(profile_id) if seed is None else seed
    return certify(value, _options(profile_id)).project()


def _snapshot(rich, compiled, solution):
    spec = compiled.context.spec
    return ShowcaseHouse(
        house_id=spec.house_id,
        seed=rich.case.inputs.seed,
        style_profile_id=spec.style_profile_id,
        style_label=solution.details.style_label,
        contour_shape=solution.plan.contour_shape,
        roof_kind=solution.sheet.roof_kind,
        full_storeys=spec.full_storeys,
        has_attic=spec.has_attic,
        terrain_mode=rich.yard.terrain_mode,
        parcel_shape=rich.yard.parcel_shape,
        yard_priority=rich.yard.priority,
        rich_case=rich,
        plan=solution.plan,
        sheet=solution.sheet,
        details=solution.details,
        result=solution.result,
        z_plus_mask=solution.z_plus_mask,
        metrics=_metrics(compiled, solution),
        passports=_passports(rich, solution),
    )


def build_showcase_house(profile_id: int, seed: int | None = None) -> ShowcaseHouse:
    return _cached_house(profile_id, seed, inference.search_trajectories)


def build_showcase_gallery(
    profile_ids: Iterable[int] = range(1, 25),
) -> tuple[ShowcaseHouse, ...]:
    return tuple(map(build_showcase_house, profile_ids))


def _inputs(rich, snapshot, mode, font=b""):
    shell = rich.case.shell
    return cad.ExportInputs(
        plan=snapshot.plan,
        details=snapshot.details,
        yard=rich.yard,
        lighting_mode=mode,
        door_opening_ids=frozenset(rich.door_kinds),
        stack_bases=rich.stack_bases,
        terrain_profiles={p.wall_id: p.knots for p in shell.profiles},
        roof_triangles=roof_triangles(shell),
        wall_thickness_m=0.25,
        font_bytes=font,
    )


def _vectors(sheet, inputs, views):
    page = drawing.pages(sheet, inputs, views)[0]
    source = inputs.plan, sheet, inputs.roof_triangles
    return {
        "facade.svg": drawing.svg(page),
        "site_plan.svg": site.render(inputs.yard, source, inputs.details, inputs.lighting_mode),
    }


@dataclass(frozen=True)
class _RenderKey:
    key: tuple[contracts.PlanIR, contracts.FacadeSheet, contracts.FacadeDetailPlan, Lighting]
    rich: data.RichSyntheticCase = field(compare=False, hash=False)
    snapshot: object = field(compare=False, hash=False)


def _scene(rich, snapshot, mode):
    inputs = _inputs(rich, snapshot, mode)
    views = elevations(snapshot.sheet, rich.case.shell.scene, inputs)
    return inputs, views, solids(views, snapshot.sheet, inputs)


@lru_cache(maxsize=64)
def _bundle(entry: _RenderKey) -> tuple[dict[str, bytes], list]:
    mode = entry.key[3]
    inputs, views, parts = _scene(entry.rich, entry.snapshot, mode)
    return _vectors(entry.key[1], inputs, views), parts


def render_showcase_views(
    item: ShowcaseHouse, lighting_mode: Lighting = Lighting.DAY
) -> dict[str, bytes]:
    entry = _RenderKey((item.plan, item.sheet, item.details, lighting_mode), item.rich_case, item)
    vectors, parts = _bundle(entry)
    return vectors | {"mesh.glb": mesh.glb(parts)}


def export_showcase_bundle(
    item: ShowcaseHouse, output_dir: Path, lighting_mode: Lighting = Lighting.DAY
) -> contracts.ExportManifest:
    font = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf").read_bytes()
    inputs = _inputs(item.rich_case, item, lighting_mode, font)
    return cad.export_package(item.sheet, item.rich_case.case.shell.scene, inputs, output_dir)


def _oklch(color: str) -> str:
    """sRGB → линейный RGB → OKLab → OKLCH для фактической краски CAD."""
    channels = (v / 255 for v in rgb(color))
    linear = tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in channels)
    to_lms = (
        (0.4122214708, 0.5363325363, 0.0514459929),
        (0.2119034982, 0.6806995451, 0.1073969566),
        (0.0883024619, 0.2817188376, 0.6299787005),
    )
    to_lab = (
        (0.2104542553, 0.793617785, -0.0040720468),
        (1.9779984951, -2.428592205, 0.4505937099),
        (0.0259040371, 0.7827717662, -0.808675766),
    )
    roots = tuple(sumprod(row, linear) ** (1 / 3) for row in to_lms)
    light, a, b = (sumprod(row, roots) for row in to_lab)
    return f"oklch({light:.5f} {hypot(a, b):.5f} {degrees(atan2(b, a)) % 360:.2f})"


def _nodes(svg):
    for node in ElementTree.fromstring(svg).iter():
        attrs = node.attrib
        key = attrs["data-element-id"]
        fill = attrs["fill"] if "fill" in attrs else "#ffffff"
        color = attrs["stroke"] if fill == "none" else fill
        yield key, attrs["data-kind"], attrs["data-material"], color


def _metadata(rich, details):
    values = {}
    flux = metrics_core.slot_flux_ulx(rich.case.table)
    for frame in rich.case.grid.slot_frames:
        values["opening:" + frame.opening_id] = dict(flux_ulx=flux[frame.slot_id])
    for d in details.decor_placements:
        values["decor:" + d.decor_id] = dict(
            catalog_item_id=d.catalog_item_id,
            style_evidence=d.style_evidence,
        )
    for v in details.attached_volumes:
        values["attached:" + v.volume_id] = dict(catalog_item_id=v.catalog_item_id)
    return values


def _passport(node, metadata):
    key, kind, material, color = node
    fields = dict(style_evidence=contracts.StyleEvidence.INFERRED)
    parent = key
    while parent and parent not in metadata:
        parent = parent.rpartition(":")[0]
    if parent:
        fields.update(metadata[parent])
    return ElementPassport(
        node_id=key,
        category=kind,
        label=f"{kind} · {key}",
        material=material,
        hex_color=color,
        oklch_text=_oklch(color),
        **fields,
    )


def _passports(rich, solution):
    # Вечер и ночь добавляют одинаковые лампы. Они меняют также индексы
    # штрихов размерных линий, поэтому читаем обе раскладки целиком.
    metadata = _metadata(rich, solution.details)
    result = {}
    for mode in (Lighting.DAY, Lighting.EVENING):
        entry = _RenderKey((solution.plan, solution.sheet, solution.details, mode), rich, solution)
        vectors, parts = _bundle(entry)
        for svg in vectors.values():
            _index_nodes(svg, metadata, result)
        for solid in parts:
            key = solid.name
            if key not in result:
                if solid.catalog_item_id is not None:
                    metadata[key] = dict(catalog_item_id=solid.catalog_item_id)
                material = solid.material or solid.kind.value
                result[key] = _passport((key, solid.kind, material, solid.color), metadata)
    return result


def _index_nodes(svg, metadata, result):
    for node in _nodes(svg):
        if node[0] not in result:
            result[node[0]] = _passport(node, metadata)
