"""Small deterministic experiments. No dependency on real plans or weights."""

import torch

from tools.hybrid.gf862.core import drawing, net, repair, study, targets, totals


def house():
    s = dict(f=0, lo=0.0, hi=4.0, room="r", use="living", area=11)
    w = dict(length=4.0, normal=[1.0, 0.0], neighbours=[], doors=[], spans=[s])
    return dict(id="dev", rooms=["r"], source="fresh", floors=1, walls=[w, w, w, w])


def test_repair_protocol():
    p = house()
    m = net.Network("multi").eval()
    a = [study.sample(p, targets.teacher(p, i, False), "multi") for i in range(8)]
    assert all(t["metrics"]["full"] for t in a)
    bad, ids = repair.damage(p, a, 0)
    assert len(ids) == 4 and all(not bad[i]["metrics"]["geo"] for i in ids)
    assert all(t["metrics"]["full"] for t in a)
    r = repair.compare(p, m, bad, ids, 123)
    for k in repair.STRATEGIES:
        arm = r["arms"][k]
        assert len(arm["edits"]) == 4
        for e in arm["edits"]:
            i = e["index"]
            masked = set(e["mask"])
            if k != "wall":
                assert len(masked) == len(r["causes"][i])
            for j, (u, v) in enumerate(zip(e["child"]["tokens"], bad[i]["tokens"], strict=True)):
                assert j in masked or u == v
        assert arm["frozenChanges"] == 0


def test_replay_and_comparisons():
    a = [0.0, 1.0, 1.0, 1.0]
    b = [0.0, 0.0, 0.0, 1.0]
    diff = totals.paired(a, b)
    assert diff["wins"] == 2 and diff["ties"] == 2
    assert diff["p"] == 0.5 and diff["mean"] == 0.5
    assert diff == totals.paired(a, b)
    p = house()
    torch.manual_seed(862)
    m = net.Network("multi").eval()
    out = study.series(p, m, 11)
    assert len(out["samples"]) == 8
    for item in out["samples"]:
        assert drawing.decode(p, item["tokens"], "multi") == item["walls"]
    assert totals.measures(out)["first"] == out["samples"][0]["metrics"]["full"]
    assert len(study.pseudo([p], [out])) == len(out["portfolio"])
