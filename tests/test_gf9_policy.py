from tools.hybrid.gf9 import policy


def test_equal_permissions_and_budget():
    jobs = policy.requests()
    assert len(jobs) == 10
    assert len({tuple(j.values()) for j in jobs}) == 10
    assert sum(j["locked"] for j in jobs) == 1
    assert len(policy.GEOMETRY) == 31
    assert len(policy.PAINT) == 6


def test_alternate_removes_duplicates():
    assert policy.alternate([2, 1, 4, 5], [2, 3, 5, 6]) == [2, 1, 3, 4]


def test_best_teaching_geometry_respects_locks():
    job = policy.requests()[-1]
    result = {"ok": True, "lux": 125, "a": 80, "windows": 2, "outside": ["1-1"]}
    rows = [{"action": policy.GEOMETRY[2], "result": result}]
    base = dict(result, lux=100, windows=0, outside=[])
    assert policy.teach_window(base, rows, job) == policy.GEOMETRY[0]
    assert policy.teach_window(base, rows, dict(job, locked=False)) == policy.GEOMETRY[2]


def test_separate_targets():
    job = policy.requests()[0]
    assert policy.gain_score(100, 105, job["goal"]) == 100
    assert policy.gain_score(100, 102, job["goal"]) == 40
    assert policy.gain_score(100, 95, job["goal"]) == 0



def test_decoder_never_reads_proposals_or_test_outcomes():
    from tools.hybrid.gf9 import learn

    doc = {"features": [1.0], "nodes": [[0.0, 1.0], [1.0, 2.0]]}
    scaling = learn.scaling([doc])
    net = learn.Decoder(1, 2)
    order = learn.infer(net.eval(), scaling, [doc])
    assert len(order) == 10
    for job, actions in zip(policy.requests(), order, strict=True):
        policy.validate(actions, job)
    assert order == learn.infer(net, scaling, [dict(doc, rows=None, previews=None)])


def test_primary_count_is_joint():
    from tools.hybrid.gf9 import results

    goal = policy.requests()[0]
    base = {"lux": 100}
    assert results.metrics(base, {"lux": 105, "finish": {"plaster": 100}}, goal)["s"] == 100
    assert results.metrics(base, {"lux": 100, "finish": {"plaster": 100}}, goal)["s"] == 50
    assert results.metrics(base, {"lux": 150, "finish": {"plaster": 30}}, goal)["s"] == 65


def test_rule_tries_both_palettes_and_keeps_four_chances():
    doc = {
        "previews": [
            dict(grid=1, edge=1, clear=1, gap=1, lintel=1, aspect=1, heads=0,
                 glass=0, projected=i, delta=i)
            for i, _ in enumerate(policy.GEOMETRY)
        ],
        "colors": [dict(p, contrast=0.4, score=100) for p in policy.PAINT],
    }
    for job in policy.requests():
        result = policy.rule(doc, job)
        assert len({x["theme"] for x in result}) == 2
        assert all(x["dw"] or x["up"] for x in result)
        policy.validate(result, job)


def test_wrong_tone_material_pair_is_rejected():
    import pytest

    actions = [dict(g, theme=7, material="wood") for g in policy.GEOMETRY[:4]]
    with pytest.raises(ValueError, match="finish"):
        policy.validate(actions, policy.requests()[0])


def test_counterfactual_preserves_houses_and_has_no_matches():
    ids = list(range(100))
    shuffled = policy.derange(ids)
    assert sorted(shuffled) == ids
    assert all(a != b for a, b in zip(ids, shuffled, strict=True))
    assert policy.derange(ids) == shuffled


def test_reports_do_not_count_a_partial_outcome_as_success():
    from tools.hybrid.gf9 import results

    jobs = [
        {"methods": {"net": {"s": 99.99}, "rule": {"s": 100}}} for _ in range(10)
    ]
    assert results.paired(jobs, "net", "rule")["losses"] == 10
    assert results.paired(jobs, "net", "rule")["ci"] == [-100, -100]


def test_forbid_zero_only_removes_unchanged_windows():
    import torch

    from tools.hybrid.gf9 import learn

    logits = [torch.zeros(s) for s in [(4,), (4, 4), (4, 4, 2), (3,), (6,)]]
    logits[1][0, 0] = 20
    job = policy.requests()[0]
    assert all(not a["up"] and not a["dw"] for a in learn.decode(logits, job))
    next_four = learn.decode(logits, job, require_windows=True)
    policy.validate(next_four, job)
    assert all(a["up"] or a["dw"] for a in next_four)
