"""Регрессии финальной оценки gf#730."""

import numpy
import pytest

from genfacade import config
from genfacade.metrics import realism, visual


def test_kid_draws_proper_subsets():
    cfg = config.load().metrics.visual
    assert visual.subset_size(348, cfg) == 100
    assert visual.subset_size(15, cfg) < 15
    assert visual.subset_size(2, cfg) == 2


def test_exclude_entire_house():
    # Каждый дом содержит близнецов, вне дома ближайшая стена другого класса.
    x = numpy.array([[0], [0], [4], [4]], float)
    y = 4 - x
    groups = numpy.repeat([0, 1], 2)
    assert realism.group_hits(x, y, groups, groups).mean() == 0
    assert realism.group_hits(x, x, groups, groups).mean() == 0.5
    with pytest.raises(ValueError):
        realism.group_hits(x, y, groups * 0, groups * 0)


def test_paired_resampling():
    from tools.final_eval.dist import fid, resamples

    weights = resamples(3, 100, 0)
    assert (weights.sum(axis=1) == 3).all()
    assert (weights > 1).any()
    x = numpy.arange(6.0).reshape(3, 2)
    assert fid(
        x @ (x + 1).T, x @ x.T, (x + 1) @ (x + 1).T, numpy.array([1, 0, 2])
    ) == pytest.approx(2)


def test_reject_modified_archive(tmp_path):
    from tools.final_eval.freeze import verify

    (tmp_path / "SHA256SUMS").write_text("")
    with pytest.raises(ValueError, match="SHA256SUMS"):
        verify(tmp_path)


def test_fid_against_explicit_covariance():
    from tools.final_eval.dist import fid

    rng = numpy.random.default_rng(42)
    x, y = rng.normal(size=(6, 3)), rng.normal(size=(8, 3))
    w, v = numpy.array([1, 0, 2, 1, 1, 1]), numpy.array([2, 0, 2, 0, 0, 3, 1, 1])
    a, b = numpy.repeat(x, w, axis=0), numpy.repeat(y, v, axis=0)
    ca, cb = numpy.cov(a.T), numpy.cov(b.T)
    expected = ((a.mean(0) - b.mean(0)) ** 2).sum() + numpy.trace(ca + cb)
    expected -= 2 * numpy.sqrt(numpy.linalg.eigvals(ca @ cb)).sum()
    assert fid(x @ y.T, x @ x.T, y @ y.T, w, v) == pytest.approx(expected)


def test_kid_expected_and_spread():
    from tools.final_eval.dist import masks

    x = numpy.arange(6.0).reshape(3, 2)
    y = x + 1
    w = numpy.ones((1, 3), int)
    _, values, spread = masks(x, y, w, w, config.load().metrics.visual, 0)

    def mean(a, b, exclude):
        return numpy.mean(
            [
                (1 + i @ j / 2) ** 3
                for p, i in enumerate(a)
                for q, j in enumerate(b)
                if not exclude or p != q
            ]
        )

    assert values[0] == pytest.approx(mean(x, x, True) + mean(y, y, True) - 2 * mean(x, y, False))
    assert spread > 0


def test_common_domain_and_micro():
    from tools.final_eval import run, score

    rows = [{"PASS": 1, "Отказ": 0, "Окна": [2, 1, 0]}, {"PASS": 0, "Отказ": 1, "Окна": [0, 0, 5]}]
    cuts = dict(run.slices(["st-a", "ffh-b"], {"gpt": rows}))
    assert cuts["common-valid"].tolist() == [0]
    assert cuts["freefarmhouse"].tolist() == [1]
    result = score.aggregate(rows, numpy.ones((1, 2), int))
    assert result["PASS"][0] == 0.5
    assert result["Окна P"][0] == pytest.approx(2 / 3)
    assert result["Окна R"][0] == pytest.approx(2 / 7)
    assert result["Окна F1"][0] == pytest.approx(0.4)


def test_replay_small_archive(house, tmp_path, monkeypatch, cfg):
    """Без сети и реального архива. Проверяем полный путь от листов до обеих таблиц."""
    import hashlib
    import json

    from genfacade.schema import Mode
    from tools.final_eval import docs, freeze, run

    def write(path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data))

    ids = [f"{src}-{i}" for src in ("st", "ffh", "sd") for i in range(3)]
    settings = cfg.metrics.model_dump(mode="json")
    settings["realtest"]["bootstrap"] = 3
    settings["realism"]["subsets"] = 2
    methods = ["manual", "gpt", "random", "grid"]
    write(
        tmp_path / "manifest.json",
        {"inputs": ids, "methods": methods, "config": {"metrics": settings}},
    )
    sheet = house.model_dump(mode="json")
    for mode in Mode:
        for i in ids:
            for k in (*methods, "input"):
                refused = k == "gpt" and i == ids[0]
                write(tmp_path / mode / k / f"{i}.json", {"refusal": {}} if refused else sheet)
                if not refused:
                    write(tmp_path / "reports" / mode / k / f"{i}.json", {"status": "PASS"})
    entry = {"fails": {}, "n": 0, "pan": 0, "unique": 0, "slope": 0}
    write(tmp_path / "summary.json", {m: {k: entry for k in methods} for m in Mode})
    write(tmp_path / "millimetres.json", {m: {k: [0, 0] for k in methods} for m in Mode})
    checks = tmp_path / "SHA256SUMS"
    checks.write_text(
        "".join(
            f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(tmp_path)}\n"
            for p in tmp_path.rglob("*.json")
        )
    )
    monkeypatch.setattr(freeze, "CHECKSUM", hashlib.sha256(checks.read_bytes()).hexdigest())
    monkeypatch.setattr(
        visual, "features", lambda images, c: numpy.array([x.mean((0, 1)) for x in images])
    )
    for name in ("metrics-results", "facadebench-baselines"):
        (tmp_path / f"{name}.md").write_text("<!-- summary730 --><!-- /summary730 -->")
    blocks = list(run.evaluate(tmp_path, tmp_path / "cache"))
    docs.publish(blocks, tmp_path, tmp_path)
    assert "common-valid · N = 8" in (tmp_path / "facadebench-baselines.md").read_text()
    assert "real-half" in (tmp_path / "metrics-results.md").read_text()
    path = tmp_path / "metrics-results.md"
    expected = path.read_text() + "\nМатериал следующего исследования.\n"
    path.write_text(expected)
    docs.publish(blocks, tmp_path, tmp_path)
    assert path.read_text() == expected
    assert blocks[0][3]["gpt"]["PASS"][0] == pytest.approx(8 / 9)
    write(tmp_path / "manifest.json", {})
    with pytest.raises(ValueError, match="manifest.json"):
        freeze.verify(tmp_path)
