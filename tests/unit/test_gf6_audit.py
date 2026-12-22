"""Safety envelope and rejection certification for logged candidate scenes."""

import pytest

from tools.hybrid.gf6 import audit


def sample():
    return dict(
        lux={"1-1": 250.0, "1-2": 350.0},
        rays={"1-1": 4, "1-3": 3},
        privateRays=7,
        light=250.0,
        axes=0.5,
        checks=[1, 0],
        applied=[100, 101],
        outlets=2,
    )


@pytest.mark.parametrize(
    "bad",
    [
        dict(lux={"1-1": 250.0, "1-2": 330.0}),
        dict(rays={"1-1": 2, "1-3": 4}, privateRays=6),
        dict(checks=[0, 1]),
        dict(outlets=1),
        dict(applied=[100]),
        dict(light=249.0),
        dict(axes=0.45),
        dict(axes=None),
    ],
)
def test_local_damage_is_detected(bad):
    with pytest.raises(ValueError):
        audit.validate_result(sample(), sample() | bad)


def test_tolerance_is_relative_to_original():
    audit.validate_result(sample(), sample() | dict(lux={"1-1": 250.0, "1-2": 332.5}))


def test_changed_door_is_detected():
    def house(x):
        return {"input": {"fixed": [[dict(kind="entry", u=x, width=0.9)]]}}

    with pytest.raises(ValueError):
        audit.validate_scene(house(2.5), house(2.65))


def test_replay_checks_real_geometry_even_with_matching_scores(tmp_path, monkeypatch):
    import hashlib

    from tools.hybrid.gf6 import experiment, pilot, report

    for name in ("card", "plan", "project", "audit", "observed"):
        (tmp_path / f"{name}.json").write_bytes(b"{}")
    home = dict(id="sample", dir=tmp_path, sha256=hashlib.sha256(b"{}" * 5).hexdigest())
    menu = [dict(id=i, risk=False, margin=50) for i in range(10)]

    def scene(width):
        return {"input": {"fixed": [[dict(kind="window", width=width)]]}}

    base = dict(ok=True, menu=menu, result=sample() | dict(living=250.0), project=scene(1))
    first = dict(ok=True, menu=menu, result=sample() | dict(living=300.0), project=scene(1.3))

    class Engine:
        def query(self, house, path):
            assert house == home
            if not path:
                return base
            return first if path == [0] else dict(ok=False, reason="corner")

    class Policy:
        def logits(self, prompts):
            return [[10 - i for i in range(10)]]

    plan = dict(base=base, orders=dict(net=[0, 1, 2], greedy=[0, 1, 2]))
    data = experiment.run_house(home, Engine(), Policy(), plan)
    monkeypatch.setattr(report, "OUT", tmp_path)
    pilot.atomic(tmp_path / "planned/sample.json", plan)
    trace = tmp_path / "traces/sample.json"
    pilot.atomic(trace, data)
    assert audit.house_audit(home, Engine()) == {"corner": 10}
    data["runs"]["agent"][0]["project"] = scene(7)
    pilot.atomic(trace, data)
    with pytest.raises(ValueError, match="Different"):
        audit.house_audit(home, Engine())
    data = pilot.read(trace)
    data["runs"]["agent"][0]["project"] = scene(1.3)
    data["runs"]["agent"][0]["logits"][0] += 1
    pilot.atomic(trace, data)
    with pytest.raises(ValueError, match="Different initial predictions"):
        audit.house_audit(home, Engine())
