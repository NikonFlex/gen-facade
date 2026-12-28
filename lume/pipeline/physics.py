"""Одна геометрия оболочки для квадратуры и экспорта. Все локальные Z от пола."""

from dataclasses import dataclass
from itertools import pairwise

from lume import compiler, contracts, geometry, ingest, intent, rays
from lume.geometry.terrain import MM
from lume.rays.geometry import Triangle
from lume.rays.light import FULL

from .domains import InpaintingError, build_domains
from .generation import GenerationRequest, Lighting


@dataclass(frozen=True)
class House:
    source: ingest.PlanInput
    site: contracts.SiteIR
    resolved: intent.ResolvedIntent
    lighting: Lighting


@dataclass(frozen=True)
class Assessment:
    context: compiler.CompileContext
    light: tuple[rays.HeightAssessment, ...]


def triangles(surface: geometry.Surface) -> tuple[Triangle, ...]:
    # Последняя вершина стены лежит на карнизе, вне линии узлов рельефа.
    points = [(x / MM, y / MM, z / MM) for x, y, z in surface.vertices_mm]
    return tuple((points[-1], start, end) for start, end in pairwise(points[:-1]))


def _shell(house: House, light: Lighting) -> geometry.SceneBuild:
    kind = house.resolved.roof_request
    roof = geometry.RoofOptions() if kind is None else geometry.RoofOptions(kind=kind)
    shell = geometry.build_scene(
        house.source.plan, house.site, house.resolved.spec, geometry.SceneOptions(roof=roof)
    )
    additions = tuple(
        contracts.ShadingElement(
            element_id=m.element_id,
            shading_class=contracts.ShadingClass.ATTACHED,
            attenuation_permille=FULL,
        )
        for m in light.attached
    )
    elements = shell.scene.shading_elements + additions
    return shell.model_copy(
        update={"scene": shell.scene.model_copy(update={"shading_elements": elements})}
    )


def _frame(
    frame: geometry.SlotFrame, slot: contracts.CandidateSlot, lighting: Lighting
) -> rays.SlotFrame:
    x, y, z = frame.point_m
    if len(slot.candidates) == 1:
        z = frame.sill_m + slot.candidates[0].height_m / 2
    return rays.SlotFrame(
        slot_id=frame.slot_id,
        threshold_ulx=lighting.threshold_ulx,
        local=lighting.local,
        origin_floor_m=(x, y, z),
        outward=frame.normal[:2],
    )


def _trace(
    site: contracts.SiteIR, shell: geometry.SceneBuild, grid: geometry.LatticeBuild, light: Lighting
) -> tuple[rays.HeightAssessment, ...]:
    frames = tuple(
        _frame(f, slot, light) for f, slot in zip(grid.slot_frames, grid.lattice.slots, strict=True)
    )
    surfaces = tuple(
        rays.ShadeMesh(element_id=s.element_id, triangles_floor_m=triangles(s))
        for s in shell.surfaces
    )
    options = rays.RayOptions(
        meshes=surfaces + light.attached,
        frames=frames,
        ground_abs_m=min((p.z for p in site.terrain_samples), default=0.0),
        z_floor0_abs_m=shell.scene.z_floor0_abs_m,
        fence_height_m=light.fence_height_m,
        delta_ulx=light.delta_ulx,
        azimuths=light.azimuths,
        elevations=light.elevations,
    )
    traces = rays.trace_slots(shell.scene, grid.lattice, site, options)
    return tuple(
        rays.evaluate_neighbor_uncertainty(trace.events, trace.threshold_ulx, trace.request)
        for trace in traces
    )


def assess(
    request: GenerationRequest, house: House
) -> Assessment | intent.IntentRefusal | ingest.InputRefusal:
    light = house.lighting
    try:
        shell = _shell(house, light)
        grid = build_domains(request, house.source, shell, house.resolved)
        if isinstance(grid, intent.IntentRefusal):
            return grid
        measured = _trace(house.site, shell, grid, light)
    except InpaintingError:
        raise
    except ValueError as exc:
        return ingest.InputRefusal(code=contracts.RefusalCode.INVALID_SITE, reason=str(exc))
    return Assessment(_context(house, shell, grid, measured), measured)


def ray_table(measured, light):
    return contracts.RayTable(
        entries=tuple(contracts.RayEntry.model_validate(a.entry) for a in measured),
        delta_ulx=light.delta_ulx,
    )


def _context(
    house: House,
    shell: geometry.SceneBuild,
    grid: geometry.LatticeBuild,
    measured: tuple[rays.HeightAssessment, ...],
) -> compiler.CompileContext:
    light = house.lighting
    table = ray_table(measured, light)
    empty = {frame.slot_id: frozenset[str]() for frame in grid.slot_frames}
    return compiler.CompileContext(
        plan=house.source.plan,
        scene=shell,
        lattice=grid,
        rays=table,
        rooms=house.source.room_graph,
        spec=house.resolved.spec,
        provenance=house.site.provenance,
        min_flux_ulx={r.room_id: light.threshold_ulx for r in house.source.room_graph.rooms},
        observers=empty if light.observers is None else light.observers,
        views=empty if light.views is None else light.views,
    )
