"""Учебные планы без окон. Измерения хранятся отдельно от условия модели."""

from collections.abc import Iterable
from dataclasses import dataclass
from hashlib import sha256
from math import hypot

from pydantic import BaseModel

from lume import contracts
from lume.contracts.base import FROZEN_CONFIG
from lume.data.records import Record, SourcePin, Split

SOURCE = "layout-study"


class Layout(BaseModel):
    model_config = FROZEN_CONFIG
    plan: contracts.PlanIR
    windows: tuple[contracts.PlanOpening, ...]
    spec: contracts.HouseSpec
    site: contracts.SiteIR
    seed: int

    def record(self, split: Split) -> Record:
        body = self.model_dump_json().encode()
        pin = SourcePin(source_id=SOURCE, version="1", body_sha256=sha256(body).hexdigest())
        return Record(split, pin, lambda: body)


def read_layouts(records: Iterable[Record], *, training_only: bool) -> tuple[Layout, ...]:
    rows = tuple(records)
    allowed = (Split.TRAIN,) if training_only else (Split.TRAIN, Split.VAL)
    if any(row.split not in allowed for row in rows):
        raise PermissionError("Недопустимый сплит")
    if not rows or any((r.pin.source_id, r.pin.version) != (SOURCE, "1") for r in rows):
        raise ValueError("Нужны записи layout-study версии 1")
    layouts = []
    seen = set()
    for row in rows:
        body = row.read()
        if sha256(body).hexdigest() != row.pin.body_sha256:
            raise ValueError("Неверная сумма записи")
        layout = Layout.model_validate_json(body)
        plan = layout.plan
        if plan.mode != contracts.PlanMode.BLANK_CUBE or any(
            not o.is_main_entrance for o in plan.openings
        ):
            raise ValueError("Вход содержит лишние проёмы")
        if plan.walls in seen:
            raise ValueError("Повтор корпуса")
        seen.add(plan.walls)
        layouts.append(layout)
    return tuple(layouts)


def _scaled_walls(plan, sx, sy):
    def move(point):
        return contracts.Point2D(x=point.x * sx, y=point.y * sy)

    return tuple(
        w.model_copy(update=dict(start=move(w.start), end=move(w.end))) for w in plan.walls
    )


def _zones(plan, ratios):
    return tuple(
        z.model_copy(
            update=dict(start_m=z.start_m * ratios[z.wall_id], end_m=z.end_m * ratios[z.wall_id])
        )
        for z in plan.forbidden_zones_floor1
    )


def _pitch(plan, wall_id):
    wing_id = next(w.wing_id for w in plan.walls if w.wall_id == wall_id)
    wing = next(w for w in plan.wings if w.wing_id == wing_id)
    return wing.eave_height_m / wing.full_storeys


def _blocked(plan, o):
    return any(
        z.overlaps_span(o) and o.sill_m < _pitch(plan, o.wall_id)
        for z in plan.forbidden_zones_floor1
    )


@dataclass(frozen=True)
class Calibration:
    examples: tuple[Layout, ...]

    def balanced(self, seed: int) -> tuple[Layout, ...]:
        """Один вариант на каждый исходный дом, совместный перенос проёмов и стены."""
        return tuple(self._variant(item, seed + i) for i, item in enumerate(self.examples))

    @staticmethod
    def _variant(base: Layout, seed: int) -> Layout:
        rng = contracts.make_rng(seed)
        sx, sy = (0.94 + 0.12 * rng.random() for _ in range(2))

        walls = _scaled_walls(base.plan, sx, sy)

        def length(w):
            return hypot(w.end.x - w.start.x, w.end.y - w.start.y)

        ratios = {
            a.wall_id: length(b) / length(a) for a, b in zip(base.plan.walls, walls, strict=True)
        }

        def shift(o):
            k = ratios[o.wall_id]
            return o.model_copy(update=dict(offset_m=o.offset_m * k, width_m=o.width_m * k))

        plan = base.plan.model_copy(
            update=dict(
                plan_id=f"balanced-{seed}",
                walls=walls,
                openings=tuple(map(shift, base.plan.openings)),
                forbidden_zones_floor1=_zones(base.plan, ratios),
            )
        )
        windows = tuple(o for o in map(shift, base.windows) if not _blocked(plan, o))
        return base.model_copy(update=dict(plan=plan, windows=windows, seed=seed))

    def generate(self, seed: int) -> Layout:
        rng = contracts.make_rng(seed)
        base = self.examples[int(rng.random() * len(self.examples))]
        scale = 0.94 + 0.12 * rng.random()

        walls = _scaled_walls(base.plan, scale, scale)
        lengths = {w.wall_id: hypot(w.end.x - w.start.x, w.end.y - w.start.y) for w in walls}
        entries = tuple(
            o.model_copy(update=dict(offset_m=o.offset_m * scale, width_m=o.width_m * scale))
            for o in base.plan.openings
        )
        plan = base.plan.model_copy(
            update=dict(
                plan_id=f"sample-{seed}",
                walls=walls,
                openings=entries,
                forbidden_zones_floor1=_zones(base.plan, {w.wall_id: scale for w in walls}),
            )
        )
        # Переносим интервалы и плотность образца, размеры берём из общего пула.
        sizes = [o for item in self.examples for o in item.windows]
        windows = []
        for o in base.windows:
            center = (o.offset_m + o.width_m / 2) * scale
            donor = sizes[int(rng.random() * len(sizes))]
            for width, height in ((donor.width_m, donor.height_m), (o.width_m * scale, o.height_m)):
                x = center - width / 2
                if (
                    x < 0
                    or x + width > lengths[o.wall_id]
                    or any(
                        b.wall_id == o.wall_id
                        and b.offset_m < x + width
                        and x < b.offset_m + b.width_m
                        and b.sill_m < o.sill_m + height
                        and o.sill_m < b.sill_m + b.height_m
                        for b in (*entries, *windows)
                    )
                ):
                    continue
                pitch = _pitch(plan, o.wall_id)
                candidate = o.model_copy(update=dict(offset_m=x, width_m=width, height_m=height))
                if (
                    not _blocked(plan, candidate)
                    and o.sill_m + height <= (1 + int(o.sill_m / pitch)) * pitch + 1e-8
                ):
                    windows.append(candidate)
                    break
        return base.model_copy(update=dict(plan=plan, windows=tuple(windows), seed=seed))


def calibrate(records: Iterable[Record]) -> Calibration:
    return Calibration(read_layouts(records, training_only=True))
