import json
from pathlib import Path

import pytest

from tools.hybrid.gf825.learn import predict_dir, train_dir


def _write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def _make_dataset(root: Path) -> None:
    for i in range(4):
        rows = [
            {"features": {"a": float(i + 1), "b": 0.0}, "ok": True},
            {"features": {"a": float(-i - 1), "b": 0.0}, "ok": False},
        ]
        _write_json(
            root / "train" / f"h{i:02d}.json",
            {"id": f"tr-{i:02d}", "key": f"k-tr-{i:02d}", "rows": rows},
        )
    _write_json(
        root / "menu" / "m01.json",
        {
            "id": "te-01",
            "key": "k-te-01",
            "rows": [
                {"features": {"a": 5.0, "b": 0.0}},
                {"features": {"a": -5.0, "b": 0.0}},
            ],
        },
    )
    _write_json(
        root / "menu" / "m02.json",
        {"id": "te-02", "key": "k-te-02", "rows": []},
    )


def test_train_and_predict_deterministic_and_separable(tmp_path: Path) -> None:
    root_a = tmp_path / "a"
    root_b = tmp_path / "b"
    _make_dataset(root_a)
    _make_dataset(root_b)

    fit_a = train_dir(root_a)
    fit_b = train_dir(root_b)
    assert fit_a == fit_b
    assert fit_a["counts"] == {"houses": 4, "rows": 8, "pos": 4, "neg": 4}
    assert fit_a["accuracy"] == 1.0
    assert (root_a / "weights.pt").is_file()
    assert (root_a / "fit.json").is_file()

    scores_a = predict_dir(root_a)
    scores_b = predict_dir(root_b)
    assert scores_a == scores_b
    assert set(scores_a.keys()) == {"te-01", "te-02"}
    assert scores_a["te-02"] == []
    assert scores_a["te-01"][0] > scores_a["te-01"][1]


def test_refuses_overwrite(tmp_path: Path) -> None:
    _make_dataset(tmp_path)
    train_dir(tmp_path)
    with pytest.raises(FileExistsError):
        train_dir(tmp_path)
    predict_dir(tmp_path)
    with pytest.raises(FileExistsError):
        predict_dir(tmp_path)


def test_rejects_leakage_schema_mismatch_nonfinite_and_duplicates(
    tmp_path: Path,
) -> None:
    # Duplicate id in train
    dup = tmp_path / "dup"
    _make_dataset(dup)
    _write_json(
        dup / "train" / "h99.json",
        {
            "id": "tr-00",
            "key": "k-unique",
            "rows": [{"features": {"a": 1.0, "b": 0.0}, "ok": True}],
        },
    )
    with pytest.raises(ValueError, match="Дубль"):
        train_dir(dup)

    # Leakage by key in menu
    leak = tmp_path / "leak"
    _make_dataset(leak)
    train_dir(leak)
    _write_json(
        leak / "menu" / "m03.json",
        {
            "id": "te-03",
            "key": "k-tr-00",
            "rows": [{"features": {"a": 1.0, "b": 0.0}}],
        },
    )
    with pytest.raises(ValueError, match="Пересечение"):
        predict_dir(leak)

    # Schema mismatch in menu
    bad_schema = tmp_path / "schema"
    _make_dataset(bad_schema)
    train_dir(bad_schema)
    _write_json(
        bad_schema / "menu" / "m03.json",
        {
            "id": "te-03",
            "key": "k-te-03",
            "rows": [{"features": {"a": 1.0, "c": 0.0}}],
        },
    )
    with pytest.raises(ValueError, match="Схема"):
        predict_dir(bad_schema)

    # Non-finite value in train
    bad_num = tmp_path / "nan"
    _make_dataset(bad_num)
    _write_json(
        bad_num / "train" / "h00.json",
        {
            "id": "tr-00",
            "key": "k-tr-00",
            "rows": [{"features": {"a": float("nan"), "b": 0.0}, "ok": True}],
        },
    )
    with pytest.raises(ValueError, match="Неконечное"):
        train_dir(bad_num)
