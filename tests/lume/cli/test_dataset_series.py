"""Проверки команды dataset на опубликованных файлах."""

import json
from collections import Counter

import pytest

from lume import cli, contracts, data


def _args(tmp_path, mode, count, **extra):
    config = tmp_path / "config.json"
    config.write_text(json.dumps(dict(mode=mode, count=count, **extra)))
    return ["dataset", "--config", str(config), "--seed", "936", "--output", str(tmp_path / mode)]


def _series(tmp_path, mode, count, **extra):
    assert cli.main(_args(tmp_path, mode, count, **extra)) == 0
    directory = tmp_path / mode
    report = json.loads((directory / "report.json").read_bytes())["result"]
    plans = [json.loads(row) for row in (directory / "plans.jsonl").read_bytes().splitlines()]
    assert len(plans) == count == report["count"]
    for row in plans:
        plan = contracts.PlanIR.model_validate(row["plan"])
        assert plan.mode is contracts.PlanMode.WITH_OPENINGS
        assert len(plan.openings) > len(row["doors"])
    return report, plans


def test_balanced_replay_and_training(tmp_path):
    report, plans = _series(tmp_path, "balanced", 24)
    assert set(report["styles"].values()) == {1}
    assert sorted(row["recipe"]["style_profile_id"] for row in plans) == list(range(1, 25))
    for key in ("template", "roof"):
        assert sorted(Counter(p["recipe"][key] for p in plans).values()) == [4] * 6
    from lume.data.series import training_records
    from lume.data.study import read_layouts

    folder = tmp_path / "balanced"
    rows = training_records(folder)
    layouts = read_layouts(rows, training_only=True)
    for layout, row in zip(layouts, plans, strict=True):
        assert len(layout.plan.openings) == 1 and layout.plan.openings[0].is_main_entrance
        assert {o.opening_id for o in layout.windows} == {
            o["opening_id"] for o in row["plan"]["openings"]
        } - row["doors"].keys()
    repeat = tmp_path / "repeat"
    args = _args(tmp_path, "balanced", 24)
    assert cli.main(args) == 1
    assert cli.main([*args[:-1], str(repeat)]) == 0
    for path in folder.iterdir():
        assert path.read_bytes() == (repeat / path.name).read_bytes()
    with (folder / "layouts.jsonl").open("ab") as out:
        out.write(b" ")
    with pytest.raises(ValueError):
        training_records(folder)


def test_realistic_joint_distribution(tmp_path):
    report, rows = _series(tmp_path, "realistic", 59)
    assert report["reference"]["count"] == 59
    joint = Counter((r["recipe"]["full_storeys"], r["recipe"]["roof"]) for r in rows)
    assert joint == {
        (1, "gable"): 29,
        (1, "hip"): 20,
        (1, "flat"): 1,
        (1, "shed"): 1,
        (2, "gable"): 3,
        (2, "hip"): 2,
        (2, "flat"): 3,
    }
    assert len({str(r["plan"]["walls"]) for r in rows}) == 59


def test_stress(tmp_path):
    report, rows = _series(tmp_path, "stress", 4)
    assert report["short_m"]["min"] == 5
    assert any(p["recipe"]["has_attic"] for p in rows)
    assert any(p["recipe"]["template"] == data.Template.U for p in rows)


def test_experimental_pairs(tmp_path):
    _, rows = _series(tmp_path, "experimental", 4, styles=[1, 8])
    from lume.data.series import training_records
    from lume.data.study import read_layouts

    for a, b in zip(rows[::2], rows[1::2], strict=True):
        assert a["seed"] == b["seed"]
        assert a["plan"]["walls"] == b["plan"]["walls"]
        assert a["recipe"].pop("style_profile_id") == 1
        assert b["recipe"].pop("style_profile_id") == 8
        assert a["recipe"] == b["recipe"]
    folder = tmp_path / "experimental"
    with pytest.raises(ValueError):
        training_records(folder)
    for style in (1, 8):
        records = training_records(folder, style=style)
        assert len(read_layouts(records, training_only=True)) == 2


@pytest.mark.parametrize("extra", [{"split": "test"}, {"styles": [1, 1]}, {"count": 0}])
def test_bad_request_without_output(tmp_path, extra):
    args = _args(tmp_path, "experimental", **({"count": 2} | extra))
    assert cli.main(args) == 1
    assert not (tmp_path / "experimental").exists()


def test_check_and_duplicate_limit(tmp_path, monkeypatch):
    args = _args(tmp_path, "balanced", 2, attempts=1)
    assert cli.main([*args, "--check"]) == 0
    original = data.house_layout
    same = original(71, contracts.make_rng(71), data.RichHouseOptions())
    monkeypatch.setattr(data, "house_layout", lambda *args: same)
    assert cli.main(args) == 1
    assert not (tmp_path / "balanced").exists()


def test_exclude_previous_and_protect_split(tmp_path):
    _, before = _series(tmp_path, "balanced", 2)
    first = tmp_path / "previous"
    (tmp_path / "balanced").rename(first)
    report, after = _series(tmp_path, "balanced", 2, exclude=[str(first)])
    assert report["duplicate_retries"] > 0
    assert not {str(p["plan"]["walls"]) for p in before} & {str(p["plan"]["walls"]) for p in after}
    path = first / "report.json"
    body = json.loads(path.read_bytes())
    body["result"]["split"] = "test"
    path.write_text(json.dumps(body))
    (first / "layouts.jsonl").unlink()
    from lume.data.series import training_records

    with pytest.raises(ValueError, match="TRAIN"):
        training_records(first)


def test_require_projection(tmp_path, monkeypatch):
    from lume.pipeline import corpus

    args = _args(tmp_path, "balanced", 1, verify_training=True, attempts=1)

    def reject(_):
        raise data.UncertifiedCase("Отказ проекции")

    with monkeypatch.context() as patch:
        patch.setattr(corpus, "prepare", reject)
        assert cli.main(args) == 1
        assert not (tmp_path / "balanced").exists()
    assert cli.main(args) == 0
    from lume.data.series import training_records

    train, val = corpus.prepare(training_records(tmp_path / "balanced"))
    assert not val and train[0].target


def test_measured_profile_pin_before_read(tmp_path, monkeypatch):
    from lume.data import train_profile

    audit = tmp_path / "audit.csv"
    audit.write_text("id,split,used\nforged,train,1\nblocked,test,1\n")
    with pytest.raises(ValueError, match="реестр"):
        train_profile.measure(audit, tmp_path)
    monkeypatch.setattr(train_profile, "PROFILE", audit)
    args = _args(tmp_path, "realistic", 1)
    assert cli.main([*args, "--check"]) == 1
    assert cli.main(args) == 1
    assert not (tmp_path / "realistic").exists()


def test_coverage_of_joint_choices(tmp_path):
    report, plans = _series(tmp_path, "balanced", 12)
    coverage = Counter(f"{p['recipe']['template']}/{p['recipe']['roof']}" for p in plans)
    assert report["template_roofs"] == coverage
    assert len(coverage) == 12
