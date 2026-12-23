import json
from pathlib import Path

import pytest

from tools.hybrid.gf832.learn import predict_dir, train_dir


def _write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _make_dataset(root: Path) -> None:
    for i in range(4):
        rows = [
            {
                "features": {"a": float(i + 2), "cost": 0.0},
                "ok": True,
                "reason": "",
                "extra": 0,
                "sills": [0.0],
                "shifts": [0.0],
            },
            {
                "features": {"a": float(i + 2), "cost": 1.0},
                "ok": True,
                "reason": "",
                "extra": 0,
                "sills": [0.05],
                "shifts": [0.0],
            },
            {
                "features": {"a": float(i + 2), "cost": 2.0},
                "ok": True,
                "reason": "",
                "extra": 1,
                "sills": [0.0],
                "shifts": [0.1],
            },
            {
                "features": {"a": float(-i - 2), "cost": 0.0},
                "ok": False,
                "reason": "Изменился состав прежнего декора",
                "extra": 0,
            },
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
                {"features": {"a": 5.0, "cost": 0.0}},
                {"features": {"a": 5.0, "cost": 2.0}},
                {"features": {"a": -5.0, "cost": 0.0}},
            ],
        },
    )
    _write_json(
        root / "menu" / "m02.json",
        {"id": "te-02", "key": "k-te-02", "rows": []},
    )


def test_train_and_predict_prefers_cheaper_success(tmp_path: Path) -> None:
    root = tmp_path / "gf832"
    _make_dataset(root)
    fit = train_dir(root)
    # Per house: 3 successes with distinct costs -> 3 ordered cheap<exp pairs * 4 = 12
    assert fit["counts"]["cost_pairs"] == 12
    assert fit["cost_pairs"] == 12
    assert (root / "weights.pt").is_file()
    assert (root / "fit.json").is_file()

    scores = predict_dir(root)
    assert scores["te-02"] == []
    cheap, expensive, fail = scores["te-01"]
    assert cheap["ok"] > expensive["ok"] > fail["ok"]


def test_refuses_overwrite_and_labels_in_menu(tmp_path: Path) -> None:
    root = tmp_path / "gf832"
    _make_dataset(root)
    train_dir(root)
    with pytest.raises(FileExistsError):
        train_dir(root)
    predict_dir(root)
    with pytest.raises(FileExistsError):
        predict_dir(root)
