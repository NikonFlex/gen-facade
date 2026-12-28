"""Спуск от технических дверей на поверхность двора."""

from dataclasses import dataclass, replace

import shapely

from lume.cad import architecture, joinery, roof_dormers
from lume.cad.layers import PAVING_DEPTH, polygon
from lume.cad.model import Elevation
from lume.contracts.detailing import DoorKind
from lume.contracts.inputs import PlanOpening
from lume.contracts.yard import AccessKind, YardZoneKind, flight_steps
from lume.geometry.terrain import GARAGE_RUN_M


@dataclass(frozen=True)
class Route:
    view: Elevation
    hole: PlanOpening
    start: float
    kind: AccessKind

    def xy(self, side, run):
        middle = self.hole.offset_m + self.hole.width_m / 2
        return self.view.point(middle + side, 0, -run)[:2]

    def footprint(self, width, end):
        return shapely.Polygon(
            [
                self.xy(-width, self.start),
                self.xy(width, self.start),
                self.xy(width, end),
                self.xy(-width, end),
            ]
        )

    def slab(self, shape, ground, surface):
        def point(x, y, depth):
            return x, y, ground(x, y) if depth else surface(x, y)

        return roof_dormers.prism(shape, point, 1)

    def steps(self, ground):
        half = self.hole.width_m / 2 + 0.1
        landing = 1.05
        # В витрине поперечный уклон задаёт наибольший подъём у нижнего края.
        height = -min(ground(*self.xy(s, landing)) for s in (-half, half))
        count = max(1, flight_steps(round(height, 6)))
        rise = height / count
        begin = self.start
        for i in range(count):
            end = landing + i * 0.30
            shape = shapely.Polygon(
                [
                    self.xy(-half, begin),
                    self.xy(half, begin),
                    self.xy(half, end),
                    self.xy(-half, end),
                ]
            )
            yield shape, self.slab(shape, ground, lambda x, y, z=-i * rise: z)
            begin = end

    def ramp(self, ground, yard):
        # Граница ворот может совпадать с краем крыльца. Не расширяем съезд.
        half = self.hole.width_m / 2
        end = GARAGE_RUN_M
        shape = self.footprint(half, end)
        pads = [polygon(f.polygon_m) for f in yard.features if f.kind is YardZoneKind.PARKING_PAD]
        finish = shapely.LineString([self.xy(-half, end), self.xy(half, end)])
        offset = PAVING_DEPTH if any(p.buffer(1e-6).covers(finish) for p in pads) else 0
        dx, dy = self.view.direction()
        x0, y0 = self.xy(0, self.start)

        def surface(x, y):
            fraction = ((x - x0) * dy - (y - y0) * dx) / (end - self.start)
            return fraction * (ground(x, y) + offset)

        yield shape, self.slab(shape, ground, surface)


def entries(views, data):
    if not data.details:
        return
    kinds = {d.opening_id: d.door_kind for d in data.details.opening_details}
    for view in views:
        for hole in view.holes:
            kind = kinds[hole.opening_id] if hole.opening_id in kinds else None
            if not joinery.flush_exit(kind, hole.sill_m):
                continue
            start = architecture.plinth_layer(view, data.details).front
            role = AccessKind.RAMP if kind is DoorKind.GARAGE_GATE else AccessKind.STEP
            yield Route(view, hole, start, role)


@dataclass(frozen=True)
class Clearance:
    decks: tuple = ()
    paths: tuple = ()

    def reserved(self):
        yield from self.decks
        yield from (shape.buffer(0.4) for shape in self.paths)

    def paving(self, layers):
        if not self.paths:
            yield from layers
            return
        occupied = shapely.union_all(self.paths)
        surfaces = (
            YardZoneKind.APRON,
            YardZoneKind.PARKING_PAD,
            YardZoneKind.LAWN,
            YardZoneKind.WALKWAY,
            YardZoneKind.GARDEN_BED,
        )
        for layer in layers:
            if layer.kind in surfaces and occupied.intersects(layer.shape):
                yield replace(layer, shape=layer.shape - occupied)
            else:
                yield layer
