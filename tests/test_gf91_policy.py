import copy

import numpy
import pytest

from tools.hybrid.gf9 import policy
from tools.hybrid.gf91 import learn, orders

JOB = policy.requests()[0]


def document():
    groups = [
        dict(dw=w, up=u, scope=s, alias=4 * k + s, x=[w, u, 0, 0, 0, 0, 0, 5.0])
        for k, (w, u) in enumerate([(10, 0), (20, 0), (30, 0), (0, 10), (0, 20)])
        for s in range(4)
    ]
    return dict(groups=groups, context=[1, 2], base=dict(hash="before"))


def evidence():
    success = numpy.zeros((8, 20), dtype=bool)
    success[:5, 0:2] = True
    success[5:, 2] = True
    return orders.Evidence(success, 100 * success, numpy.zeros_like(success), numpy.zeros(8))


def test_fixed_method_maximizes_new_successes_before_total():
    rank = orders.greedy(evidence(), JOB)
    assert rank[:2] == [0, 2]
    assert sorted(rank) == list(range(20))


def test_decoding_chooses_complementary_actions_without_access_to_answers():
    doc = document()
    probs = numpy.linspace(.9, .1, 20)
    top = orders.sequence(doc, JOB, probs, orders.Selection(evidence(), 0, False))
    net = orders.sequence(doc, JOB, probs, orders.Selection(evidence(), .9, False))
    assert top == [0, 1, 2, 3]
    assert net[:2] == [0, 2]
    assert net[0] == top[0]
    doc["outcomes"] = object()
    assert orders.sequence(doc, JOB, probs, orders.Selection(evidence(), .9, False)) == net


def test_same_alias_can_never_spend_two_attempts_and_locked_masks_are_complete():
    doc = document()
    for i, g in enumerate(doc["groups"]):
        g["alias"] = i // 4 * 4
    job = policy.requests()[-1]
    rank = orders.greedy(evidence(), job)
    assert len(rank) == 15
    for glob in [True, False]:
        ids = orders.sequence(doc, job, numpy.ones(20), orders.Selection(evidence(), .9, glob))
        assert ids == [0, 4, 8, 12]
    assert orders.unique(doc, rank) == [0, 4, 8, 12]
    assert orders.legacy(doc, job, rank) == [4, 12, 8, 0]


def test_catalogue_and_lock_reject_corrupt_labels():
    doc = document()
    job = policy.requests()[-1]
    commands = orders.commands(doc, job, [0, 2, 3, 4])
    orders.validate(doc, job, commands)
    for d in (dict(scope=1), dict(up=30), dict(theme=7), dict(material="brick")):
        bad = copy.deepcopy(commands)
        bad[0].update(d)
        with pytest.raises(ValueError):
            orders.validate(doc, job, bad)
    with pytest.raises(ValueError):
        orders.validate(doc, job, commands[:3] + commands[:1])


def test_test_features_are_independent_of_outcomes_and_do_not_repeat_locked_labels():
    doc = document()
    rows = learn.inputs([doc])
    assert rows.shape[:3] == (1, 9, 20)
    doc["outcomes"] = object()
    assert numpy.array_equal(learn.inputs([doc]), rows)


def test_group_folds_exclude_the_whole_held_out_house():
    splits = list(learn.folds(96))
    held = []
    for train, valid in splits:
        assert len(train) == 72 and len(valid) == 24
        assert set(train).isdisjoint(valid)
        held.extend(valid)
    assert sorted(held) == list(range(96))


def test_risk_order_only_reorders_the_greedy_rank_by_visible_risks():
    doc = document()
    for g in doc["groups"]:
        g["x"] = [0] * 8 + [1, 1, 1, 1, 1, 1, 0, 0, 0]
    doc["groups"][1]["x"][9] = -.05
    doc["groups"][4]["x"][12] = .3
    assert orders.by_risk(doc, [1, 6, 4, 3]) == [6, 3, 1, 4]


def test_aliases_are_canonical_before_coverage_updates_and_reporting():
    doc = document()
    for i, g in enumerate(doc["groups"]):
        g["alias"] = i // 4 * 4
    full = numpy.zeros((8, 20), dtype=bool)
    full[:5, 0] = full[:5, 4] = True
    full[5:, 6] = True
    data = orders.Evidence(full, full * 100, numpy.zeros_like(full), numpy.zeros(8))
    # A local duplicate has a different training history. It cannot change the
    # second choice on this single-wall house.
    probs = numpy.repeat([.9, .8, .7, .6, .5], 4)
    ids = orders.sequence(doc, JOB, probs, orders.Selection(data, .90, False))
    assert ids[:2] == [0, 8]
    assert orders.unique(doc, [2, 1, 4, 9, 15]) == [0, 4, 8, 12]
    with pytest.raises(ValueError):
        orders.commands(doc, JOB, [2, 4, 8, 12])
