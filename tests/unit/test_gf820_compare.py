import json

import pytest

from tools.hybrid.gf820 import compare


def job(name="flowers"):
    scales = [1, 1, 0.75, 0.65, 1.0]
    scores = [(100, 100), (95, 70), (95, 70), (85, 100), (95, 70)]
    actions = []
    for i, (scale, (s, a)) in enumerate(zip(scales, scores, strict=True)):
        result = dict(ok=i != 0, reason="" if i else "Свет", s=s, a=a)
        actions.append(dict(code=51 + i, scale=scale, x=[i, scale], result=result))
    return dict(job=name, base=dict(s=80, a=90), actions=actions)


def test_ties_keep_original_then_favour_scale_then_earlier_index():
    task = job()
    assert compare.choose(task, [4, 2, 1, 0])["idx"] == 1
    task["actions"][2]["result"]["a"] = 71
    assert compare.choose(task, [1, 2, 3])["idx"] == 2
    task["base"] = dict(s=95, a=71)
    assert compare.choose(task, [0, 1, 2])["idx"] == -1


def test_training_labels_skip_flat_groups_and_exclude_rejections():
    first, flat = job(), job("caps")
    flat["base"] = dict(s=95, a=70)
    groups = compare.training([dict(jobs=[first, flat])])
    assert groups == [([a["x"] for a in first["actions"]], [1, 4])]


def test_budgets_are_charged_for_rejections_and_use_only_input_features(monkeypatch):
    task = job()

    def predict(net, features):
        assert features == [a["x"] for a in task["actions"]]
        return [0, 4, 3, 2, 1]

    monkeypatch.setattr(compare.learn, "predict", predict)
    methods = compare.simulate(task, None)
    assert methods["base"] == dict(idx=-1, s=80, a=90, attempts=[])
    assert methods["direct"] == methods["net"] == dict(idx=-1, s=80, a=90, attempts=[0])
    assert methods["net2"] == dict(idx=4, s=95, a=70, attempts=[0, 4])
    assert methods["rule"]["attempts"] == [2]
    assert methods["rule2"]["attempts"] == [3, 2]
    assert methods["oracle"] == dict(idx=1, s=95, a=70, attempts=[0, 1, 2, 3, 4])


def panel(root, split):
    folder = root / split
    folder.mkdir()
    for i in range(2):
        data = dict(id=str(i), key=f"{split}-{i}", jobs=[job(kind) for kind in compare.JOBS])
        (folder / f"{i}.json").write_text(json.dumps(data))


def test_end_to_end_and_frozen_inputs(tmp_path, monkeypatch):
    monkeypatch.setattr(compare, "COUNT", 2)
    panel(tmp_path, "train")
    panel(tmp_path, "test")
    compare.fit(tmp_path)
    compare.evaluate(tmp_path)
    report = json.loads((tmp_path / "test.json").read_text())
    assert len(report["cases"]) == 6
    assert report["stats"]["direct"]["refused"] == 6
    assert report["jobs"]["caps"]["rule2"]["calls"] == 4
    path = tmp_path / "test" / "0.json"
    original = path.read_text()
    path.write_text(original.replace("test-0", "train-0"))
    with pytest.raises(ValueError, match="contour"):
        compare.evaluate(tmp_path)
    path.write_text(original)
    weights = tmp_path / "decor.pt"
    previous = weights.read_bytes()
    weights.write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="digest"):
        compare.evaluate(tmp_path)
    weights.write_bytes(previous)
    path = tmp_path / "train" / "0.json"
    path.write_text(path.read_text() + " ")
    with pytest.raises(ValueError, match="digest"):
        compare.evaluate(tmp_path)


def test_invalid_packet_cannot_be_used(tmp_path, monkeypatch):
    monkeypatch.setattr(compare, "COUNT", 2)
    panel(tmp_path, "train")
    path = tmp_path / "train" / "0.json"
    data = json.loads(path.read_text())
    data["jobs"][1]["job"] = data["jobs"][0]["job"]
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="jobs"):
        compare.fit(tmp_path)
