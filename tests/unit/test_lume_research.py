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


def test_calibrated_replay():
    from lume.data.study import calibrate

    gen = calibrate([example().record(data.Split.TRAIN)])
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
