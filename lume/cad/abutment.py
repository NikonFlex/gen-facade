"""Открытый участок стены главного крыла между двумя кровлями."""

from dataclasses import dataclass
from math import hypot

from shapely import affinity

from lume.cad import architecture, roof
from lume.cad.model import Elevation, Traces
from lume.contracts.detailing import WallZoneRole
from lume.contracts.enums import WingRole
from lume.contracts.inputs import WallSegment
from lume.contracts.results import Wall2DRecord


@dataclass(frozen=True)
class Junction:
    view: Elevation
    branch: str
    neighbour: str

    def outside(self, triangle):
        # Панели низкого крыла завершаются на линии примыкания. Свес высокого
        # пересекает эту линию и не должен поднимать фронтон пристройки.
        x, y = self.view.direction()
        a = self.view.segment.start
        return all(x * (v - a.y) - y * (u - a.x) <= 0.0005 for u, v, _ in triangle)

    def skin(self, data):
        if not data.details:
            return None
        zones = [z for z in data.details.finish_zones if z.wall_id == self.neighbour]
        layers = architecture.finishes_by_zone(zones)
        return next((layer for layer in layers if layer.kind is WallZoneRole.UPPER_STOREY), None)

    def surface(self, triangles):
        # Торец нижнего ската и стена заходят друг в друга на половину толщины
        # кровли. Снизу остаётся открытый проход между частями этажа.
        lower = tuple(t for t in triangles if self.outside(t))
        top = roof.section(self.view, triangles, 0)
        base = roof.section(self.view, lower, 0)
        if base.is_empty:
            raise ValueError(f"Нет сечения кровли крыла {self.branch}")
        return top - affinity.translate(base, yoff=-roof.DEPTH_M / 2)


def junctions(plan):
    high = plan.main_wing
    if not high:
        return
    main = [s for s in plan.walls if s.wing_id == high.wing_id]
    for wing in plan.wings:
        if wing.role is not WingRole.REAR or wing.eave_height_m >= high.eave_height_m:
            continue
        rear = [s for s in plan.walls if s.wing_id == wing.wing_id]
        starts = {s.start for s in rear}
        ends = {s.end for s in rear}
        left = next((s for s in main if s.end in starts), None)
        right = next((s for s in main if s.start in ends), None)
        if left is None or right is None:
            continue
        a, b = left.end, right.start
        key = f"abutment:{wing.wing_id}"
        seg = WallSegment(wall_id=key, wing_id=high.wing_id, start=a, end=b)
        wall = Wall2DRecord(
            wall_id=key, width_m=hypot(a.x - b.x, a.y - b.y), height_m=high.eave_height_m
        )
        yield Junction(Elevation(wall, seg, (), Traces((), (), ())), wing.wing_id, left.wall_id)
