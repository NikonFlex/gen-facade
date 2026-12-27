"""Детерминированная квадратура для вертикальных слотов и разделение трёх классов."""

from collections.abc import Iterable
from fractions import Fraction
from math import atan2, cos, pi, sin, tan
from typing import NamedTuple

from lume.contracts import (
    CandidateLattice,
    RayEntry,
    RayTable,
    SceneIR,
    ShadingClass,
    SiteIR,
    SiteProvenance,
)
from lume.rays.geometry import (
    Beam,
    Building,
    RayOptions,
    SlotFrame,
    Triangle,
    Vector,
    building,
    check_finite,
    crown,
    fence_faces,
    lift,
    terrain_surface,
)
from lume.rays.light import FULL, HeightRequest, RayEvent, RayModel, evaluate_neighbor_uncertainty


class SlotTrace(RayModel):
    """Для нового класса 2 меняется только request.local при повторной оценке."""

    request: HeightRequest
    threshold_ulx: int
    events: tuple[RayEvent, ...]

    def entry(self) -> RayEntry:
        result = evaluate_neighbor_uncertainty(self.events, self.threshold_ulx, self.request)
        return RayEntry.model_validate(result.entry)


class _Layer(NamedTuple):
    triangles: tuple[Triangle, ...]
    transmission: Fraction
    attached: bool


class _World(NamedTuple):
    provenance: SiteProvenance
    opaque: tuple[Triangle, ...]
    layers: tuple[_Layer, ...]
    trees: tuple[tuple[Vector, float, Fraction], ...]
    buildings: tuple[Building, ...]


def _unique(ids: Iterable[str]) -> set[str]:
    values = list(ids)
    names = set(values)
    if len(names) != len(values) or "" in names:
        raise ValueError(f"неоднозначные идентификаторы: {values}")
    return names


def _bindings(scene: SceneIR, lattice: CandidateLattice, site: SiteIR, options: RayOptions) -> None:
    if scene.z_floor0_abs_m != options.z_floor0_abs_m:
        raise ValueError("отметки чистого пола не совпадают")
    slots = _unique(s.slot_id for s in lattice.slots)
    if slots != _unique(frame.slot_id for frame in options.frames):
        raise ValueError("кадры и слоты не совпадают")
    elements = _unique(e.element_id for e in scene.shading_elements)
    if elements != _unique(mesh.element_id for mesh in options.meshes):
        raise ValueError("сетки и элементы не совпадают")
    _unique(n.neighbor_id for n in site.neighbors)
    _unique(tree.tree_id for tree in site.trees)


def _layers(scene: SceneIR, options: RayOptions) -> Iterable[_Layer]:
    meshes = {m.element_id: m.triangles_floor_m for m in options.meshes}
    floor = scene.z_floor0_abs_m
    for element in scene.shading_elements:
        triangles = tuple(
            (lift(a, floor), lift(b, floor), lift(c, floor))
            for a, b, c in meshes[element.element_id]
        )
        through = Fraction(FULL - element.attenuation_permille, FULL)
        yield _Layer(triangles, through, element.shading_class is ShadingClass.ATTACHED)


def _world(scene: SceneIR, site: SiteIR, options: RayOptions) -> _World:
    check_finite(site)
    terrain = terrain_surface(site, options.ground_abs_m)
    fence = tuple(fence_faces(site, terrain, options.fence_height_m))
    trees = tuple(
        (crown(t, terrain), t.crown_radius_m, Fraction(str(t.tau_tree))) for t in site.trees
    )
    neighbors = tuple(building(n, terrain) for n in site.neighbors)
    return _World(
        site.provenance, terrain.faces + fence, tuple(_layers(scene, options)), trees, neighbors
    )


def _sky(options: RayOptions) -> Iterable[tuple[float, float, int]]:
    # Невидимая с обратной стороны полусфера имеет нулевой вклад.
    # Яркость 1 + 2 sin(a), проекция cos(a) cos(b), телесный угол ~ cos(a).
    patches = []
    for row in range(options.elevations):
        a = (row + 0.5) * pi / (2 * options.elevations)
        band = (1 + 2 * sin(a)) * cos(a) ** 2
        for col in range(options.azimuths):
            b = ((col + 0.5) / options.azimuths - 0.5) * pi
            patches.append((b, tan(a), band * cos(b)))
    # Округление накопленного веса сохраняет сумму даже на мелкой сетке.
    total = sum(w for _, _, w in patches)
    budget = options.weight_budget * options.glass_permille // FULL
    partial = 0.0
    allocated = 0
    for angle, slope, w in patches:
        partial += w
        target = round(partial / total * budget)
        yield angle, slope, target - allocated
        allocated = target


def _event(beam: Beam, weight: int, world: _World) -> RayEvent:
    base = Fraction(0 if any(beam.crosses(face) for face in world.opaque) else weight)
    for center, radius, tau in world.trees:
        if beam.sees_crown(center, radius):
            base *= tau
    extra = Fraction(1)
    for layer in world.layers:
        if any(beam.crosses(face) for face in layer.triangles):
            if layer.attached:
                extra *= layer.transmission
            else:
                base *= layer.transmission
    hits = tuple(hit for house in world.buildings if (hit := house.hit(beam)) is not None)
    return RayEvent(weight=int(base), shade_weight=int(base) - int(base * extra), hits=hits)


def _slot(
    frame: SlotFrame, world: _World, options: RayOptions, sky: tuple[tuple[float, float, int], ...]
) -> SlotTrace:
    origin = lift(frame.origin_floor_m, options.z_floor0_abs_m)
    bearing = atan2(frame.outward[1], frame.outward[0])
    rays = []
    for offset, slope, weight in sky:
        direction = (cos(bearing + offset), sin(bearing + offset), slope)
        rays.append(_event(Beam(origin, direction), weight, world))
    request = HeightRequest(
        slot_id=frame.slot_id,
        provenance=world.provenance,
        total_weight=options.weight_budget,
        outdoor_ulx=options.outdoor_ulx,
        delta_ulx=options.delta_ulx,
        local=frame.local,
    )
    return SlotTrace(request=request, events=tuple(rays), threshold_ulx=frame.threshold_ulx)


def trace_slots(
    scene: SceneIR, lattice: CandidateLattice, site: SiteIR, options: RayOptions
) -> tuple[SlotTrace, ...]:
    """Вернуть события в порядке решётки. Изменение любой сетки требует новой трассировки."""
    _bindings(scene, lattice, site, options)
    frames = {f.slot_id: f for f in options.frames}
    world = _world(scene, site, options)
    sky = tuple(_sky(options))
    return tuple(_slot(frames[s.slot_id], world, options, sky) for s in lattice.slots)


def build_ray_table(
    scene: SceneIR, lattice: CandidateLattice, site: SiteIR, options: RayOptions
) -> RayTable:
    """Консервативная сводка. Интервалы и происхождение доступны через trace_slots."""
    traces = trace_slots(scene, lattice, site, options)
    return RayTable(delta_ulx=options.delta_ulx, entries=tuple(slot.entry() for slot in traces))
