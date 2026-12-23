import json
from pathlib import Path

import pytest

from tools.hybrid.gf830.learn import CATEGORIES, predict_dir, train_dir
from tools.hybrid.gf830.stress import compute_alternate


def _write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _make_setup(tmp_path: Path) -> Path:
    tdir = tmp_path / "train"
    _write_json(
        tdir / "h01.json",
        {
            "id": "tr-01",
            "key": "k-tr-01",
            "rows": [
                {
                    "features": {"a": 1.0, "b": 0.0},
                    "ok": False,
                    "reason": "Изменился состав прежнего декора",
                    "extra": 0,
                    "rule": 5.0,
                },
                {
                    "features": {"a": 2.0, "b": 1.0},
                    "ok": True,
                    "reason": "",
                    "extra": 1,
                    "rule": 4.0,
                },
            ],
        },
    )
    out = tmp_path / "gf830"
    _write_json(
        out / "menu" / "m01.json",
        {
            "id": "te-01",
            "key": "k-te-01",
            "rows": [
                {"features": {"a": 1.0, "b": 0.0}, "extra": 1, "rule": 9.0},
                {"features": {"a": 2.0, "b": 1.0}, "extra": 0, "rule": 1.0},
                {"features": {"a": -1.0, "b": 0.0}, "extra": 0, "rule": 5.0},
            ],
        },
    )
    _write_json(
        out / "menu" / "m02.json",
        {"id": "te-02", "key": "k-te-02", "rows": []},
    )
    train_dir(out, [tdir])
    predict_dir(out)
    return out


def test_compute_alternate_shapes_and_matches_scores(tmp_path: Path) -> None:
    out = _make_setup(tmp_path)
    scores = json.loads((out / "scores.json").read_text(encoding="utf-8"))
    alt = compute_alternate(out)
    assert (out / "alternate.json").is_file()
    assert alt["te-02"] == []

    entries = alt["te-01"]
    assert len(entries) == 3
    for i, entry in enumerate(entries):
        assert entry["first"] == i
        assert len(entry["blind"]) == 3
        assert set(entry["feedback"].keys()) == set(CATEGORIES)
        for cat in CATEGORIES:
            assert len(entry["feedback"][cat]) == 3

    matched = entries[scores["te-01"]["first"]]
    for a, b in zip(matched["blind"], scores["te-01"]["blind"], strict=True):
        assert abs(a - b) <= 1e-4


def test_compute_alternate_refuses_overwrite_and_detects_mismatch(
    tmp_path: Path,
) -> None:
    out = _make_setup(tmp_path)
    compute_alternate(out)
    with pytest.raises(FileExistsError):
        compute_alternate(out)

    # Corrupt scores.json and verify mismatch rejection
    (out / "alternate.json").unlink()
    scores = json.loads((out / "scores.json").read_text(encoding="utf-8"))
    scores["te-01"]["blind"][0] += 1.0
    _write_json(out / "scores.json", scores)
    with pytest.raises(ValueError, match="Несовпадение"):
        compute_alternate(out)
