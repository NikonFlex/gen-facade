import json
from pathlib import Path

import pytest

from tools.hybrid.gf829.learn import predict_dir, train_dir

DECOR_REASON = "Изменился состав прежнего декора"


def _write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _make_dataset(root: Path) -> None:
    for i in range(4):
        rows = [
            {
                "features": {"a": float(i + 2), "b": 0.0},
                "ok": True,
                "reason": "",
                "extra": 1,
            },
            {
                "features": {"a": float(-i - 2), "b": 1.0},
                "ok": False,
                "reason": DECOR_REASON,
                "extra": 1,
            },
            {
                "features": {"a": -1.0, "b": 0.0},
                "ok": False,
                "reason": "Потеря света",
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
                {"features": {"a": 5.0, "b": 0.0}},
                {"features": {"a": -5.0, "b": 1.0}},
            ],
        },
    )
    _write_json(
        root / "menu" / "m02.json",
        {"id": "te-02", "key": "k-te-02", "rows": []},
    )


def test_train_and_predict_two_heads_and_pairwise_deterministic(tmp_path: Path) -> None:
    a = tmp_path / "a"
    b = tmp_path / "b"
    _make_dataset(a)
    _make_dataset(b)

    fit_a = train_dir(a)
    fit_b = train_dir(b)
    assert fit_a == fit_b
    assert fit_a["counts"] == {
        "houses": 4,
        "rows": 12,
        "pos": 4,
        "neg": 8,
        "decor": 4,
        "pairs": 4,
    }
    assert fit_a["accuracy_ok"] == 1.0
    assert fit_a["accuracy_decor"] == 1.0

    scores_a = predict_dir(a)
    scores_b = predict_dir(b)
    assert scores_a == scores_b
    assert scores_a["te-02"] == []
    p_ok, p_bad = scores_a["te-01"]
    assert 0.0 <= p_ok["ok"] <= 1.0
    assert 0.0 <= p_ok["decor"] <= 1.0
    assert p_ok["ok"] > p_bad["ok"]
    assert p_bad["decor"] > p_ok["decor"]


def test_refuses_overwrite_leakage_and_labels_in_menu(tmp_path: Path) -> None:
    _make_dataset(tmp_path)
    train_dir(tmp_path)
    with pytest.raises(FileExistsError):
        train_dir(tmp_path)
    predict_dir(tmp_path)
    with pytest.raises(FileExistsError):
        predict_dir(tmp_path)

    # Reject labels inside menu
    labeled = tmp_path / "labeled"
    _make_dataset(labeled)
    train_dir(labeled)
    _write_json(
        labeled / "menu" / "m03.json",
        {
            "id": "te-03",
            "key": "k-te-03",
            "rows": [{"features": {"a": 1.0, "b": 0.0}, "ok": True}],
        },
    )
    with pytest.raises(ValueError, match="метк|ok|reason"):
        predict_dir(labeled)

    # Reject leakage by key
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
