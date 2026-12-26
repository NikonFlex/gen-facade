"""Кодирование и декодирование Гибкой Архитектурной Решётки (gf#862, Блок 1)."""

import math
from statistics import median

from genfacade.schema import (
    Element,
    ElementClass,
    Opening,
    OpeningKind,
    Sample,
    SideFacade,
    VariantKind,
)
from tools.hybrid.gf862.grid.schema import (
    AXIS_CLUSTER_TOL_M,
    AXIS_TOL_M,
    CLERESTORY_MIN_SILL_M,
    DEFAULT_SPACING_MM,
    EPS,
    FLOOR_HEIGHT_M,
    FLOOR_WINDOW_MAX_SILL_M,
    GRID_STEP_M,
    HEAD_EXCEPTION_M,
    MIN_REGULAR_STEP_M,
    PLAN_MATCH_TOL_M,
    SINGLE_BAY_MAX_W_M,
    SPAN_INCLUDE_MARGIN_M,
    AxisMode,
    ElevationGroup,
    GridPrimitive,
    HouseGrid,
    OpeningShape,
    OpeningType,
    PlanOpeningRef,
    TextureSpec,
    WallAxisPlan,
    WallGrid,
)

OPENING_TYPE_MAP = {
    ElementClass.WINDOW: OpeningType.WINDOW,
    ElementClass.DOOR: OpeningType.DOOR,
    ElementClass.GARAGE_DOOR: OpeningType.GARAGE_DOOR,
}


def snap_grid(value: float) -> float:
    return round(round(value / GRID_STEP_M) * GRID_STEP_M, 6)


def _floor_height(sample: Sample) -> float:
    heights = sample.sheet.spec.floor_heights_m
    if not heights:
        return FLOOR_HEIGHT_M
    return float(median(heights))


def _floor_of(elem: Element, default_fh: float) -> int:
    if elem.floor is not None:
        return int(elem.floor)
    return max(0, int(math.floor((elem.y_m + EPS) / default_fh)))


def _element_shape(elem: Element) -> OpeningShape:
    variant = elem.variant
    if variant is None:
        return OpeningShape.RECT
    if variant.kind is VariantKind.ARCH:
        return OpeningShape.ARCH
    if variant.kind is VariantKind.OVAL:
        return OpeningShape.ROUND
    if variant.kind is VariantKind.SLOPE:
        return OpeningShape.SLOPE
    return OpeningShape.RECT


def _is_opening(elem: Element) -> bool:
    return elem.cls in OPENING_TYPE_MAP


def _assign_group(
    facade: SideFacade, elem: Element, default_eaves: float
) -> tuple[int, int, float]:
    center = elem.x_m + elem.w_m / 2.0
    for run in facade.runs:
        if run.x0_m - EPS <= center <= run.x1_m + EPS:
            return (run.part, run.floors, round(run.eaves_m, 4))
    return (0, facade.side.index * 0 + len(facade.runs), round(default_eaves, 4))


def _build_elevation_groups(
    sample: Sample,
    default_fh: float,
) -> tuple[tuple[ElevationGroup, ...], dict[tuple[int, str], int]]:
    spec = sample.sheet.spec
    grouped_elems: dict[tuple[int, int, float], list[tuple[int, Element]]] = {}
    elem_raw_group: dict[tuple[int, str], tuple[int, int, float]] = {}

    for facade in sample.sheet.facades:
        s_idx = facade.side.index
        for elem in facade.elements:
            if not _is_opening(elem):
                continue
            part_id, part_floors, eaves = _assign_group(facade, elem, spec.eaves_m)
            key = (part_id, part_floors or spec.floors, eaves)
            grouped_elems.setdefault(key, []).append((_floor_of(elem, default_fh), elem))
            elem_raw_group[(s_idx, elem.id)] = key

    if not grouped_elems:
        default_group = ElevationGroup(
            group_id=0,
            floors=spec.floors,
            eaves_m=round(spec.eaves_m, 4),
            head_by_floor={},
            sill_std_by_floor={},
            sill_floor_by_floor={},
            clerestory_by_floor={},
        )
        return (default_group,), {}

    keys_sorted = sorted(grouped_elems.keys())
    key_to_id = {k: idx for idx, k in enumerate(keys_sorted)}
    groups = tuple(
        _make_elevation_group(key_to_id[key], key[1], key[2], grouped_elems[key])
        for key in keys_sorted
    )
    elem_group_id = {ek: key_to_id[gk] for ek, gk in elem_raw_group.items()}
    return groups, elem_group_id


def _make_elevation_group(
    group_id: int,
    floors: int,
    eaves_m: float,
    items: list[tuple[int, Element]],
) -> ElevationGroup:
    by_floor: dict[int, list[Element]] = {}
    for floor, elem in items:
        by_floor.setdefault(floor, []).append(elem)

    head_map: dict[int, float] = {}
    sill_std: dict[int, float] = {}
    sill_floor: dict[int, float] = {}
    clerestory: dict[int, float] = {}
    for floor, elems in sorted(by_floor.items()):
        wins = [e for e in elems if e.cls is ElementClass.WINDOW]
        heads = [e.y_m + e.h_m for e in (wins or elems)]
        head_map[floor] = snap_grid(float(median(heads)))
        sills = [e.y_m for e in wins]
        std = [s for s in sills if FLOOR_WINDOW_MAX_SILL_M <= s < CLERESTORY_MIN_SILL_M]
        flr = [s for s in sills if s < FLOOR_WINDOW_MAX_SILL_M]
        clr = [s for s in sills if s >= CLERESTORY_MIN_SILL_M]
        if std:
            sill_std[floor] = snap_grid(float(median(std)))
        if flr:
            sill_floor[floor] = snap_grid(float(median(flr)))
        if clr:
            clerestory[floor] = snap_grid(float(median(clr)))

    return ElevationGroup(
        group_id=group_id,
        floors=floors,
        eaves_m=eaves_m,
        head_by_floor=head_map,
        sill_std_by_floor=sill_std,
        sill_floor_by_floor=sill_floor,
        clerestory_by_floor=clerestory,
    )


def _cluster_axes(openings: list[Element]) -> tuple[float, ...]:
    anchors = [e for e in openings if e.w_m <= SINGLE_BAY_MAX_W_M] or openings
    centers = sorted(e.x_m + e.w_m / 2.0 for e in anchors)
    if not centers:
        return ()
    clusters: list[list[float]] = [[centers[0]]]
    for c in centers[1:]:
        if c - clusters[-1][-1] <= AXIS_CLUSTER_TOL_M:
            clusters[-1].append(c)
        else:
            clusters.append([c])
    snapped = sorted({snap_grid(float(median(cl))) for cl in clusters})
    return tuple(snapped)


def _try_symmetric_mirror(length_m: float, axes: tuple[float, ...]) -> WallAxisPlan | None:
    if len(axes) < 2:
        return None
    half_len = length_m / 2.0
    used: set[int] = set()
    half_axes: list[float] = []
    has_center = False
    for idx, u in enumerate(axes):
        if idx in used:
            continue
        if abs(u - half_len) <= AXIS_TOL_M:
            has_center = True
            used.add(idx)
            continue
        mirror_u = length_m - u
        match = next(
            (
                j
                for j, v in enumerate(axes)
                if j not in used and j != idx and abs(v - mirror_u) <= AXIS_TOL_M
            ),
            None,
        )
        if match is None:
            return None
        used.add(idx)
        used.add(match)
        half_axes.append(snap_grid(min(u, mirror_u)))

    reconstructed = sorted(
        {
            *half_axes,
            *(round(length_m - u, 6) for u in half_axes),
            *([round(half_len, 6)] if has_center else []),
        }
    )
    return WallAxisPlan(
        mode=AxisMode.SYMMETRIC_MIRROR,
        length_m=length_m,
        axes_m=tuple(reconstructed),
        half_axes_m=tuple(sorted(half_axes)),
        has_center_axis=has_center,
    )


def _try_regular_rhythm(length_m: float, axes: tuple[float, ...]) -> WallAxisPlan | None:
    if len(axes) < 3:
        return None
    steps = [axes[i + 1] - axes[i] for i in range(len(axes) - 1)]
    step_m = snap_grid(float(median(steps)))
    if step_m < MIN_REGULAR_STEP_M:
        return None
    origin = snap_grid(axes[0])
    reconstructed = tuple(round(origin + i * step_m, 6) for i in range(len(axes)))
    if any(abs(r - a) > AXIS_TOL_M for r, a in zip(reconstructed, axes, strict=True)):
        return None
    return WallAxisPlan(
        mode=AxisMode.REGULAR_RHYTHM,
        length_m=length_m,
        axes_m=reconstructed,
        origin_m=origin,
        step_m=step_m,
    )


def _build_axis_plan(length_m: float, openings: list[Element]) -> WallAxisPlan:
    axes = _cluster_axes(openings)
    sym = _try_symmetric_mirror(length_m, axes)
    if sym is not None:
        return sym
    reg = _try_regular_rhythm(length_m, axes)
    if reg is not None:
        return reg
    return WallAxisPlan(mode=AxisMode.FREE_ASYMMETRIC, length_m=length_m, axes_m=axes)


def _pick_sill_horizon(group: ElevationGroup, floor: int, elem: Element) -> float:
    if elem.cls is not ElementClass.WINDOW:
        return 0.0
    if elem.y_m >= CLERESTORY_MIN_SILL_M and floor in group.clerestory_by_floor:
        return group.clerestory_by_floor[floor]
    if elem.y_m < FLOOR_WINDOW_MAX_SILL_M and floor in group.sill_floor_by_floor:
        return group.sill_floor_by_floor[floor]
    return group.sill_std_by_floor.get(floor, snap_grid(elem.y_m))


def _match_plan_openings(
    openings: list[Element],
    plan_list: list[Opening],
) -> tuple[dict[str, Opening], list[tuple[int, Opening]]]:
    matched: dict[str, Opening] = {}
    used: set[int] = set()
    for elem in openings:
        best_idx: int | None = None
        best_dist = PLAN_MATCH_TOL_M + EPS
        for idx, p_op in enumerate(plan_list):
            if idx in used:
                continue
            if (p_op.kind is OpeningKind.WINDOW) != (elem.cls is ElementClass.WINDOW):
                continue
            dist_x = abs(elem.x_m - p_op.x_m)
            dist_w = abs(elem.w_m - p_op.width_m)
            if dist_x <= PLAN_MATCH_TOL_M + EPS and dist_w <= PLAN_MATCH_TOL_M + EPS:
                dist = max(dist_x, dist_w)
                if dist <= best_dist:
                    best_dist = dist
                    best_idx = idx
        if best_idx is not None:
            used.add(best_idx)
            matched[elem.id] = plan_list[best_idx]
    unmatched = [(idx, p_op) for idx, p_op in enumerate(plan_list) if idx not in used]
    return matched, unmatched


def _primitive_from_plan_opening(
    side_index: int,
    plan_idx: int,
    p_op: Opening,
    eaves_m: float,
) -> GridPrimitive:
    is_win = p_op.kind is OpeningKind.WINDOW
    sill = 0.9 if is_win else 0.0
    head = min(eaves_m, 2.4 if is_win else 2.1)
    if head <= sill:
        sill = 0.0
        head = eaves_m
    return GridPrimitive(
        elem_id=f"plan_{side_index}_{plan_idx}",
        kind=OpeningType.WINDOW if is_win else OpeningType.DOOR,
        shape=OpeningShape.RECT,
        floor=0,
        group_id=0,
        span_start=0,
        span_end=0,
        center_offset_m=0.0,
        width_m=snap_grid(p_op.width_m),
        sill_m=sill,
        head_m=head,
        sill_residual_m=0.0,
        head_residual_m=0.0,
        fixed_from_plan=True,
        added_from_plan=True,
        plan_x_m=p_op.x_m,
        plan_width_m=p_op.width_m,
    )


def _span_and_supports(
    elem: Element,
    axes: tuple[float, ...],
) -> tuple[int, int, tuple[float, ...]]:
    if not axes:
        return 0, 0, ()
    x0 = elem.x_m
    x1 = elem.x_m + elem.w_m
    covered = [
        i
        for i, u in enumerate(axes)
        if x0 - SPAN_INCLUDE_MARGIN_M <= u <= x1 + SPAN_INCLUDE_MARGIN_M
    ]
    if len(covered) >= 2:
        supports = (snap_grid(x0), *tuple(axes[i] for i in covered), snap_grid(x1))
        return covered[0], covered[-1], supports
    center = x0 + elem.w_m / 2.0
    nearest = min(range(len(axes)), key=lambda i: abs(axes[i] - center))
    return nearest, nearest, ()


def _encode_primitive(
    elem: Element,
    axes: tuple[float, ...],
    group: ElevationGroup,
    floor: int,
    plan_match: Opening | None,
) -> GridPrimitive:
    span_start, span_end, supports = _span_and_supports(elem, axes)
    center = elem.x_m + elem.w_m / 2.0
    axis_center = (axes[span_start] + axes[span_end]) / 2.0 if axes else snap_grid(center)
    center_offset = snap_grid(center - axis_center)
    sill_horizon = _pick_sill_horizon(group, floor, elem)
    head_horizon = group.head_by_floor.get(floor, snap_grid(elem.y_m + elem.h_m))
    raw_sill_res = elem.y_m - sill_horizon
    raw_head_res = (elem.y_m + elem.h_m) - head_horizon
    sill_res = 0.0 if abs(raw_sill_res) <= HEAD_EXCEPTION_M else snap_grid(raw_sill_res)
    head_res = 0.0 if abs(raw_head_res) <= HEAD_EXCEPTION_M else snap_grid(raw_head_res)
    width_q = snap_grid(elem.w_m)
    sill_out = snap_grid(sill_horizon + sill_res)
    head_out = snap_grid(head_horizon + head_res)
    cols = elem.variant.cols if elem.variant is not None else 1
    rows = elem.variant.rows if elem.variant is not None else 1
    return GridPrimitive(
        elem_id=elem.id,
        kind=OPENING_TYPE_MAP[elem.cls],
        shape=_element_shape(elem),
        floor=floor,
        group_id=group.group_id,
        span_start=span_start,
        span_end=span_end,
        center_offset_m=center_offset,
        width_m=width_q,
        sill_m=sill_out,
        head_m=head_out,
        sill_residual_m=round(raw_sill_res, 6),
        head_residual_m=round(raw_head_res, 6),
        supports=supports,
        cols=cols,
        rows=rows,
        fixed_from_plan=plan_match is not None,
        plan_x_m=plan_match.x_m if plan_match is not None else None,
        plan_width_m=plan_match.width_m if plan_match is not None else None,
    )


def _wall_texture(sample: Sample) -> TextureSpec:
    mats = sample.sheet.spec.materials
    mat_id = mats[0].id if mats else "plaster"
    return TextureSpec(material_id=mat_id, angle_deg=90.0, spacing_mm=DEFAULT_SPACING_MM)


def _collect_plan_refs(sample: Sample) -> tuple[PlanOpeningRef, ...]:
    if sample.plan is None:
        return ()
    refs: list[PlanOpeningRef] = []
    for side in sample.plan.sides:
        for op in side.openings:
            if op.external:
                refs.append(PlanOpeningRef(side.index, op.x_m, op.width_m, op.kind.value))
    return tuple(refs)


def encode_house(sample: Sample, *, mode2: bool = False) -> HouseGrid:
    """Кодирует Sample в многостенную Гибкую Архитектурную Решётку."""
    default_fh = _floor_height(sample)
    groups, elem_group_id = _build_elevation_groups(sample, default_fh)
    group_by_id = {g.group_id: g for g in groups}
    plan_sides = {s.index: s.openings for s in sample.plan.sides} if sample.plan else {}
    texture = _wall_texture(sample)

    walls: list[WallGrid] = []
    for facade in sample.sheet.facades:
        s_idx = facade.side.index
        openings = [e for e in facade.elements if _is_opening(e)]
        axis_plan = _build_axis_plan(facade.side.length_m, openings)
        if mode2:
            ext_plan = [o for o in plan_sides.get(s_idx, []) if o.external]
            plan_matches, unmatched_plan = _match_plan_openings(openings, ext_plan)
        else:
            plan_matches, unmatched_plan = {}, []
        prims = [
            _encode_primitive(
                elem,
                axis_plan.axes_m,
                group_by_id[elem_group_id[(s_idx, elem.id)]],
                _floor_of(elem, default_fh),
                plan_matches.get(elem.id),
            )
            for elem in openings
        ]
        for plan_idx, p_op in unmatched_plan:
            prims.append(
                _primitive_from_plan_opening(s_idx, plan_idx, p_op, sample.sheet.spec.eaves_m)
            )
        walls.append(
            WallGrid(
                side_index=s_idx,
                length_m=facade.side.length_m,
                floors=sample.sheet.spec.floors,
                eaves_m=sample.sheet.spec.eaves_m,
                axis_plan=axis_plan,
                texture=texture,
                primitives=tuple(prims),
            )
        )

    return HouseGrid(
        house_id=sample.id,
        floors=sample.sheet.spec.floors,
        floor_height_m=default_fh,
        elevation_groups=groups,
        walls=tuple(walls),
        plan_openings=_collect_plan_refs(sample) if mode2 else (),
        mode2=mode2,
    )


def _decode_axes(plan: WallAxisPlan) -> tuple[float, ...]:
    if plan.mode is AxisMode.SYMMETRIC_MIRROR:
        half = plan.half_axes_m
        center = (round(plan.length_m / 2.0, 6),) if plan.has_center_axis else ()
        return tuple(sorted({*half, *center, *(round(plan.length_m - u, 6) for u in half)}))
    if plan.mode is AxisMode.REGULAR_RHYTHM:
        return tuple(round(plan.origin_m + i * plan.step_m, 6) for i in range(len(plan.axes_m)))
    return plan.axes_m


def decode_house(grid: HouseGrid) -> list[dict[str, object]]:
    """Декодирует HouseGrid обратно в плоские координаты всех стен."""
    decoded: list[dict[str, object]] = []
    for wall in grid.walls:
        axes = _decode_axes(wall.axis_plan)
        openings: list[dict[str, object]] = []
        for prim in wall.primitives:
            if prim.fixed_from_plan and prim.plan_x_m is not None and prim.plan_width_m is not None:
                x_m = prim.plan_x_m
                w_m = prim.plan_width_m
            else:
                axis_center = (axes[prim.span_start] + axes[prim.span_end]) / 2.0 if axes else 0.0
                center = axis_center + prim.center_offset_m
                w_m = prim.width_m
                x_m = center - w_m / 2.0
            y_m = prim.sill_m
            h_m = prim.head_m - prim.sill_m
            openings.append(
                {
                    "id": prim.elem_id,
                    "kind": prim.kind.value,
                    "shape": prim.shape.value,
                    "floor": prim.floor,
                    "x": x_m if prim.fixed_from_plan else round(x_m, 6),
                    "y": round(y_m, 6),
                    "w": w_m if prim.fixed_from_plan else round(w_m, 6),
                    "h": round(h_m, 6),
                    "head": round(prim.head_m, 6),
                    "head_residual_m": prim.head_residual_m,
                    "fixed_from_plan": prim.fixed_from_plan,
                    "added_from_plan": prim.added_from_plan,
                }
            )
        decoded.append(
            {
                "side_index": wall.side_index,
                "length": wall.length_m,
                "floors": wall.floors,
                "spacing_mm": wall.texture.spacing_mm,
                "axis_mode": wall.axis_mode.value,
                "openings": openings,
                "windows": [
                    {
                        "x": o["x"],
                        "y": o["y"],
                        "w": o["w"],
                        "h": o["h"],
                        "shape": o["shape"],
                        "floor": o["floor"],
                    }
                    for o in openings
                ],
            }
        )
    return decoded
