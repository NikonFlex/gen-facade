import copy

import pytest
import torch

from tools.hybrid.gf88 import network
from tools.hybrid.gf815 import graph, play
from tools.hybrid.gf816 import experiment


def house():
    node = dict(
        wall=0,
        index=0,
        floor=1,
        room="a",
        use="living",
        role="garden",
        area=18,
        panes=2,
        u=2.5,
        b=0.3,
        t=2.4,
        length=5,
        width=1.6,
        height=2.1,
        to=5,
        axes=[2.5],
    )
    node["from"] = 0
    base = dict(lux=200, a=60, ok=True, garden=False, flags=[True] * 12)
    x = dict.fromkeys(network.KEYS, 1)
    x.update(coords=[[[2.5, 0.3, 2.4, 1.6]]], level=3)
    a = dict(
        code=5,
        x=x,
        hint=[1.0, 2.0, 3.0, 4.0, 5.0, 6.0],
        outside=[],
        modes=["linked"],
        result=dict(base, garden=True),
    )
    b = copy.deepcopy(a)
    b.update(code=1000, result=dict(base, garden=True, lux=230))
    b["x"]["coords"][0][0][2] = 2.5
    return dict(
        id="sample",
        nodes=[node],
        edges={k: [] for k in graph.EDGES},
        actions=[a, b],
        base=base,
        oldCount=1,
    )


def test_separate_legacy_and_full_menus():
    d = house()
    old = experiment.prefix(d)
    assert len(old["actions"]) == 1
    assert len(d["actions"]) == 2
    scene, replies = play.separate(old)
    assert play.ceiling(scene, 10, replies)["s"] == 30
    d["oldCount"] = 2
    with pytest.raises(ValueError):
        experiment.prefix(d)


def test_training_inputs_match_inference_and_ignore_current_answer():
    doc = house()
    batch = experiment.pack([doc])
    assert batch.x.shape == (2, 12, 61)
    assert batch.x[0, 0, -6:].tolist() == doc["actions"][0]["hint"]
    assert torch.equal(batch.x[0, 0], experiment.features(doc["base"], doc["actions"][0], 5, []))
    doc["actions"][0]["result"] = dict(ok=False, reason="fault")
    other = experiment.pack([doc])
    assert torch.equal(batch.x[0], other.x[0])
    assert not torch.equal(batch.y[0], other.y[0])
    doc["actions"][1]["hint"] = [float("nan")] * 6
    with pytest.raises(ValueError):
        experiment.pack([doc])


def test_sill_and_top_detection_uses_only_images_and_original_opening():
    import numpy

    from tools.hybrid.gf816 import sight

    before = numpy.zeros((160, 160), dtype=numpy.float32)
    before[40:128, 50:110] = 1
    after = numpy.zeros_like(before)
    after[36:116, 50:110] = 1
    source = dict(b=0.3, t=2.5, u=1.5, width=1.5)
    for field, shift in (("t", 10), ("b", 30)):
        x = sight.strips(before, after, source, field)
        assert numpy.isfinite(x).all()
        assert sight.SHIFTS[x[:, 0].argmin()] == shift
        assert numpy.array_equal(x, sight.strips(before, after, dict(source, answer=99), field))


def test_sight_measures_changed_boundaries_and_removes_duplicate_goals():
    from tools.hybrid.gf816 import summary

    jobs = [dict(id="h", methods=dict(graph=dict(pick=3)))] * 3
    a = dict(id="h", wall=0, index=0, field="t", code=3, truth=10, prediction=5, template=10)
    b = dict(a, field="b", truth=0, prediction=0, template=0)
    report = summary.visual(jobs, [a, b, dict(b, code=4)])
    assert report["all"]["n"] == 2
    assert report["moved"] == dict(n=1, exact=0, template=1, within5=1, mean_cm=5.0)
    with pytest.raises(ValueError):
        summary.visual(jobs, [a, a])


def test_repeated_loss_changes_dimension_before_giving_up():
    from tools.hybrid.gf816 import feedback

    width = dict(dw=20, up=0, down=0)
    garden = dict(dw=0, up=0, down=0)
    height = dict(dw=0, up=5, down=0)
    response = dict(ok=False, reason="декор", flags=[dict(id=41, wall=2, kind="lost")])
    history = [(1, width, response), (2, dict(width, dw=10), response)]
    menu = {3: width, 5: garden, 8: height}
    assert list(feedback.retry(menu, history, False)) == [8]
    assert feedback.retry(menu, history[:1], False) == menu
    assert feedback.retry(menu, [history[0], (2, width, dict(response, flags=[]))], False) == menu
    assert list(feedback.retry({3: width, 5: garden}, history + [history[0]], False)) == [5]
    assert feedback.retry(menu, [history[0], (2, width, dict(ok=True))], False) == menu
