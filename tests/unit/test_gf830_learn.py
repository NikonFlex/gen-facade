import json
from pathlib import Path

import pytest

from tools.hybrid.gf830.learn import (
    CATEGORIES,
    classify_reason,
    predict_dir,
    train_dir,
)


def _write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _make_dataset(root: Path) -> tuple[list[Path], Path]:
    t1 = root / "src1"
    t2 = root / "src2"
    for i in range(2):
        _write_json(
            t1 / f"h{i:02d}.json",
            {
                "id": f"tr1-{i:02d}",
                "key": f"k-tr1-{i:02d}",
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
                    {
                        "features": {"a": -2.0, "b": 0.0},
                        "ok": False,
                        "reason": "Потеря света 6%",
                        "extra": 0,
                        "rule": 3.0,
                    },
                ],
            },
        )
    _write_json(
        t2 / "h02.json",
        {
            "id": "tr2-00",
            "key": "k-tr2-00",
            "rows": [
                {
                    "features": {"a": -1.0, "b": 1.0},
                    "ok": False,
                    "reason": "Плохой обзор из окна",
                    "extra": 0,
                    "rule": 2.0,
                },
                {
                    "features": {"a": 3.0, "b": 1.0},
                    "ok": True,
                    "reason": "",
                    "extra": 0,
                    "rule": 1.0,
                },
            ],
        },
    )
    out = root / "out"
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
    return [t1, t2], out


def test_classify_reason_priority() -> None:
    assert classify_reason("Изменился состав прежнего декора") == "decor"
    assert classify_reason("Потеря света 6%") == "light"
    assert classify_reason("Усиление тени") == "light"
    assert classify_reason("Нарушен обзор") == "privacy"
    assert classify_reason("Лишние лучи") == "privacy"
    assert classify_reason("Проблема геометрии") == "geometry"
    assert classify_reason("Другое") == "other"


def test_train_and_predict_deterministic_and_shapes(tmp_path: Path) -> None:
    train_dirs, out = _make_dataset(tmp_path)
    fit = train_dir(out, train_dirs)
    assert fit["counts"]["houses"] == 3
    assert fit["counts"]["houses_with_pairs"] == 3
    # h00: 2 fails * 2 others = 4; h01: 4; h02: 1 fail * 1 other = 1 -> 9 pairs
    assert fit["counts"]["pairs"] == 9
    assert (out / "weights.pt").is_file()
    assert (out / "fit.json").is_file()

    scores = predict_dir(out)
    assert scores["te-02"] == {
        "first": -1,
        "blind": [],
        "feedback": {c: [] for c in CATEGORIES},
    }
    te1 = scores["te-01"]
    # extra asc -> idx 1 (0, 1.0) vs idx 2 (0, 5.0) -> rule desc picks idx 2
    assert te1["first"] == 2
    assert len(te1["blind"]) == 3
    assert set(te1["feedback"].keys()) == set(CATEGORIES)
    for cat in CATEGORIES:
        assert len(te1["feedback"][cat]) == 3


def test_rejects_overwrite_leakage_and_labels(tmp_path: Path) -> None:
    train_dirs, out = _make_dataset(tmp_path)
    train_dir(out, train_dirs)
    with pytest.raises(FileExistsError):
        train_dir(out, train_dirs)
    predict_dir(out)
    with pytest.raises(FileExistsError):
        predict_dir(out)

    # Duplicate key across train dirs
    dup_out = tmp_path / "dup_out"
    _write_json(
        train_dirs[1] / "dup.json",
        {
            "id": "unique-id",
            "key": "k-tr1-00",
            "rows": [
                {
                    "features": {"a": 0.0, "b": 0.0},
                    "ok": False,
                    "reason": "x",
                    "extra": 0,
                    "rule": 1.0,
                },
            ],
        },
    )
    with pytest.raises(ValueError, match="Дубль"):
        train_dir(dup_out, train_dirs)
