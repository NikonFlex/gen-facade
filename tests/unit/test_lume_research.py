"""gf#934. Целевой фасад недоступен до сборки графа."""

import hashlib
from dataclasses import replace

import pytest

from lume import contracts, data, metrics_core
from lume.data.cottages import cottage_plan, flat_site, house_spec
from lume.pipeline import corpus


def example(width=1.0):
    from lume.data.study import Layout

    recipe = data.Recipe()
    rng = contracts.make_rng(1)
    source = cottage_plan(recipe, rng)
    entry, *windows = source.openings
    plan = source.model_copy(update=dict(openings=(entry,), mode=contracts.PlanMode.BLANK_CUBE))
    labels = tuple(w.model_copy(update=dict(width_m=width, wall_id="wall-2")) for w in windows)
    return Layout(plan=plan, windows=labels, spec=house_spec(recipe, rng), site=flat_site(), seed=1)


def test_no_free_evidence():
    from lume.pipeline.baselines import run_rule_based_baseline

    rng = contracts.make_rng(12)
    recipe = data.Recipe()
    result = run_rule_based_baseline(
        cottage_plan(recipe, rng), flat_site(), house_spec(recipe, rng)
    )
    source = result.evaluation
    bare = source.details.model_copy(update={"decor_placements": ()})
    score = metrics_core.alignment(replace(source, details=bare))
    assert score.style_attested_ratio is None and score.decor_count == 0
    assert score.alignment_score == result.metrics.alignment.alignment_score


def test_hidden_target_isolation():
    small, large = (corpus.prepare([example(w).record(data.Split.TRAIN)])[0][0] for w in (1, 2))
    assert small.condition == large.condition
    assert small.target != large.target
    assert len(small.compiled.context.lattice.fixed_openings) == 1


def test_calibration_rejects_before_read():
    from lume.data.study import calibrate

    row = example().record(data.Split.TRAIN)
    read = replace(row, read=lambda: pytest.fail("прочитано до проверки сплита"))
    for split in (data.Split.TEST, data.Split.VAL):
        with pytest.raises(PermissionError):
            calibrate([read, replace(row, split=split)])


@pytest.fixture
def calibration():
    from lume.data.study import calibrate

    return calibrate([example().record(data.Split.TRAIN)])


def test_calibrated_replay(calibration):
    gen = calibration
    a = gen.generate(7)
    assert a == gen.generate(7)
    assert a.plan.walls != gen.generate(8).plan.walls
    assert a.windows and all(o.is_main_entrance for o in a.plan.openings)
    with pytest.raises(ValueError):
        corpus.prepare([a.record(data.Split.TRAIN), a.record(data.Split.VAL)])


def _record(obj):
    body = obj.model_dump_json().encode()
    pin = data.SourcePin(
        source_id="lume", version="1", body_sha256=hashlib.sha256(body).hexdigest()
    )
    return data.Record(data.Split.TRAIN, pin, lambda: body)


def test_rich_replay_and_refuse_forged_site():
    rich = data.synthesize_rich_house(1, contracts.make_rng(1), metrics_core.total_flux_ulx)
    source = rich.case.inputs
    houses, _ = corpus.prepare([_record(source)])
    assert len(houses) == 1
    forged = source.model_copy(update=dict(site=flat_site()))
    with pytest.raises(data.UncertifiedCase):
        corpus.prepare([_record(forged)])


def test_no_self_occlusion_at_submillimetre_offset():
    # После экспорта в миллиметрах обе боковые стены оказываются наружнее.
    from lume.pipeline.study import compile_plan

    source = example()

    def move(pt):
        return pt.model_copy(update={"x": pt.x - (0.0003 if pt.x > 0 else -0.0003)})

    walls = tuple(
        w.model_copy(update=dict(start=move(w.start), end=move(w.end))) for w in source.plan.walls
    )
    plan = source.plan.model_copy(update=dict(walls=walls))
    ctx = compile_plan(plan, source.spec, source.site).context
    assert min(ray.flux_ulx for ray in ctx.rays.entries) > 0


def test_sparse_axes():
    from lume.pipeline.study import compile_plan

    x = example()
    axes = {(w.wall_id, 1): () for w in x.plan.walls}
    axes["wall-2", 1] = (2.0, 5.0)
    graph = compile_plan(x.plan, x.spec, x.site, axes=axes)
    frames = graph.context.lattice.slot_frames
    assert [f.center_m for f in frames if not f.is_main_entrance] == [2.0, 5.0]
    assert len(frames) == 3 and not any(f.wall_id == "wall-1" for f in frames)
    assert graph.problem.certificates.z_minus > 0
    for bad in ((-1.0,), (2.0, 2.0), (999.0,)):
        with pytest.raises(ValueError):
            compile_plan(x.plan, x.spec, x.site, axes=axes | {("wall-2", 1): bad})


def test_phase_not_single_point():
    from lume.pipeline.baselines import run_rule_based_baseline

    x = example()
    evaluation = run_rule_based_baseline(x.plan, x.site, x.spec).evaluation
    zones = evaluation.details.finish_zones
    zone = next(z for z in zones if z.role == contracts.WallZoneRole.GROUND_STOREY)
    triangle = zone.model_copy(
        update=dict(
            zone_id="tip",
            role=contracts.WallZoneRole.GABLE_FIELD,
            polygon_m=tuple(contracts.Point2D(x=a, y=b) for a, b in [(0, 3), (1, 4), (2, 3)]),
        )
    )

    def measure(extra):
        details = evaluation.details.model_copy(update=dict(finish_zones=(*zones, extra)))
        return metrics_core.evaluate_five_metric_groups(
            replace(evaluation, details=details)
        ).consistency.corner_phase_coherent

    assert measure(triangle)
    sliver = triangle.model_copy(
        update=dict(
            polygon_m=tuple(
                contracts.Point2D(x=a, y=b) for a, b in [(0, 3), (0, 3.000052), (1, 4), (2, 3)]
            )
        )
    )
    assert measure(sliver)
    assert not measure(zone.model_copy(update=dict(corner_phase_m=0.1, zone_id="changed")))


def test_balanced_replay(calibration):
    gen = calibration
    a = gen.balanced(123)
    assert a == gen.balanced(123) and len(a) == 1
    assert len(a[0].windows) == len(example().windows)
    assert a[0].plan.walls != example().plan.walls


def test_sizes_and_ceiling():
    from lume.pipeline.study import compile_plan, project

    x = example(1.0)
    c = compile_plan(x.plan, x.spec, x.site, sizes_m=((1.0, 1.2), (1.0, 1.5)))
    for height in (1.2, 1.5):
        path = project(
            c, [w.model_copy(update={"height_m": height}) for w in x.windows], fit_height=True
        )
        chosen = [
            s.pool[path[k]].height_m for k, s in c.slots.items() if s.frame.wall_id == "wall-2"
        ]
        assert chosen and set(chosen) == {height}


def test_entrance_accent_stays_inside_pier():
    from types import SimpleNamespace

    from lume.compiler.layout import finish

    zones = {}
    src = example()
    door = src.plan.openings[0].model_copy(update=dict(offset_m=0.14))
    wall = SimpleNamespace(
        ctx=SimpleNamespace(spec=src.spec),
        profile=SimpleNamespace(knots=((0, 0), (14, 0))),
        zero=0.2,
        width=14,
        pitch=3,
        rule=contracts.get_style_rule(1),
        wing=src.plan.wings[0],
        gable=SimpleNamespace(area=0),
        main=door,
        zone=lambda role, poly, _finish: zones.update({role: poly}),
    )
    finish(wall)
    left, _, right, _ = zones[contracts.WallZoneRole.ACCENT_BAND].bounds
    assert 0 < left < door.offset_m and door.offset_m + door.width_m < right < 14


def test_calibrated_restrictions_follow_wall():
    from math import dist

    from lume.data.study import calibrate

    x = example()
    wall = next(w for w in x.plan.walls if w.wall_id == "wall-2")
    length = dist((wall.start.x, wall.start.y), (wall.end.x, wall.end.y))
    zone = contracts.ForbiddenZone(
        wall_id=wall.wall_id, start_m=0, end_m=length, reason=contracts.ForbiddenReason.STAIR_CORE
    )
    plan = x.plan.model_copy(update=dict(forbidden_zones_floor1=(zone,)))
    changed = x.model_copy(update=dict(plan=plan))
    gen = calibrate([changed.record(data.Split.TRAIN)])
    for item in (gen.generate(7), *gen.balanced(7)):
        scaled = next(w for w in item.plan.walls if w.wall_id == wall.wall_id)
        end = dist((scaled.start.x, scaled.start.y), (scaled.end.x, scaled.end.y))
        assert item.plan.forbidden_zones_floor1[0].end_m == pytest.approx(end)
        assert not any(o.wall_id == wall.wall_id and o.sill_m < 3 for o in item.windows)
