"""Тесты извлечения признаков, нормировки, моделей и CLI обучения gf#782."""

import json
import math
from pathlib import Path

import pytest
import torch

from tools.hybrid.gf5.features import (
    FeatureSet,
    Method,
    Split,
    _action_deltas,
    _transformed_openings,
    extract_features,
    load_config,
    load_house_context,
)
from tools.hybrid.gf5.learn import _load_targets, main, rank_actions, trial_gains
from tools.hybrid.gf5.model import Normalizer


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _make_house(
    house_dir: Path,
    *,
    outline: str = "wing",
    mirror: float | None = 0.9,
    living_lux: float | None = 250.0,
    private_rays: int = 4,
    seed: int = 101,
    window_u: float = 3.0,
) -> None:
    project = {
        "version": "2.5",
        "input": {
            "plan": "wing",
            "floors": 1,
            "width": 12.0,
            "depth": 8.0,
            "level": 3.0,
            "seed": seed,
            "plot": {"front": 180},
            "neighbours": [],
            "roles": ["street", "side", "garden", "side"],
            "rooms": [
                {
                    "id": "1-1",
                    "use": "bedroom",
                    "wall": 0,
                    "floor": 1,
                    "from": 0.0,
                    "to": 6.0,
                    "floorArea": 20.0,
                },
                {
                    "id": "1-2",
                    "use": "living",
                    "wall": 2,
                    "floor": 1,
                    "from": 0.0,
                    "to": 8.0,
                    "floorArea": 28.0,
                },
                {
                    "id": "1-3",
                    "use": "bath",
                    "wall": 3,
                    "floor": 1,
                    "from": 0.0,
                    "to": 4.0,
                    "floorArea": 8.0,
                },
            ],
            "fixed": [
                [{"u": window_u, "width": 1.6, "b": 0.9, "t": 2.3, "panes": 2, "kind": "window"}],
                [],
                [{"u": 4.0, "width": 2.2, "b": 0.3, "t": 2.3, "panes": 3, "kind": "window"}],
                [{"u": 2.0, "width": 1.0, "b": 1.5, "t": 2.3, "panes": 1, "kind": "window"}],
            ],
        },
    }
    plan = {"pts": [[0.0, 0.0], [12.0, 0.0], [12.0, 8.0], [0.0, 8.0]]}
    lux = {"1-1": 210.0}
    if living_lux is not None:
        lux["1-2"] = living_lux
    audit = {
        "selected": {
            "light": 210.0,
            "privateRays": private_rays,
            "axes": None,
            "windows": 3,
            "outlets": 0,
            "quality": {
                "corner": [3, 3],
                "pier": [2, 2],
                "aspect": [3, 3],
                "aligned": [1, 1],
                "rhythm": [1, 1],
                "failRate": 0.05,
                "mirror": mirror,
            },
            "lux": lux,
            "rays": {"1-1": private_rays},
        }
    }
    _write_json(house_dir / "project.json", project)
    _write_json(house_dir / "plan.json", plan)
    _write_json(house_dir / "audit.json", audit)
    _write_json(house_dir / "card.json", {"outline": outline})


def test_trial_gains_caps_light_handles_refusal_and_zero_rays():
    base = {"living": 100.0, "privateRays": 4}
    ok, gains = trial_gains(base, {"ok": False, "reason": "pier"})
    assert ok == 0.0 and gains == (0.0, 0.0, 0.0)

    ok, gains = trial_gains(base, {"ok": True, "result": {"living": 350.0, "privateRays": 2}})
    assert ok == 1.0
    assert gains == pytest.approx((1.0, 0.5, 0.75))

    ok, gains = trial_gains(base, {"ok": True, "result": {"living": 140.0, "privateRays": 5}})
    assert gains == pytest.approx((0.4, 0.0, 0.075))

    ok, gains = trial_gains(
        {"living": 100.0, "privateRays": 0},
        {"ok": True, "result": {"living": 80.0, "privateRays": 0}},
    )
    assert ok == 1.0 and gains == (0.0, 0.0, 0.0)

    with pytest.raises(ValueError, match="Invalid living"):
        trial_gains({"living": 0.0, "privateRays": 2}, {"ok": True, "result": {"living": 100.0}})


def test_rank_actions_ignores_non_positive_and_breaks_ties_deterministically():
    order = rank_actions([-0.4, 0.25, 0.0, 0.25, -0.01], [10, 20, 30, 40, 50])
    assert order == [20, 40, 10, 30, 50]
    with pytest.raises(ValueError, match="Non-finite"):
        rank_actions([0.1, math.nan], [1, 2])


def test_features_null_mirror_missing_living_lux_and_seed_invariance(tmp_path: Path):
    cfg = load_config()
    h1 = tmp_path / "h1"
    h2 = tmp_path / "h2"
    _make_house(h1, mirror=None, seed=111)
    _make_house(h2, mirror=None, seed=999)
    act = {"id": 1, "living": 20, "standard": -10, "shift": 20}
    c1 = load_house_context(h1, cfg)
    c2 = load_house_context(h2, cfg)
    s1 = extract_features(c1, act, FeatureSet.SIMPLE, cfg)
    m1 = extract_features(c1, act, FeatureSet.MARGINS, cfg)
    m2 = extract_features(c2, act, FeatureSet.MARGINS, cfg)
    assert len(m1) > len(s1)
    assert m1 == m2
    deltas = _action_deltas(act, cfg)
    transformed = _transformed_openings(c1.openings, deltas)
    assert transformed[0][1] == pytest.approx(3.2)
    assert transformed[0][2] == pytest.approx(1.5)
    assert transformed[1][2] == pytest.approx(2.4)

    bad = tmp_path / "bad"
    _make_house(bad, living_lux=None)
    with pytest.raises(ValueError, match="Missing valid living room lux"):
        load_house_context(bad, cfg)

    straddle = tmp_path / "straddle"
    _make_house(straddle, window_u=5.8)
    with pytest.raises(ValueError, match="matched 0 rooms"):
        load_house_context(straddle, cfg)

    t_house = tmp_path / "t_house"
    _make_house(t_house, outline="t")
    bay_house = tmp_path / "bay_house"
    _make_house(bay_house, outline="bay")
    s_t = extract_features(load_house_context(t_house, cfg), act, FeatureSet.SIMPLE, cfg)
    s_bay = extract_features(load_house_context(bay_house, cfg), act, FeatureSet.SIMPLE, cfg)
    assert s_t != s_bay


def test_normalizer_masks_constant_train_feature():
    x_train = torch.tensor([[0.0, 1.0], [0.0, 3.0], [0.0, 5.0]], dtype=torch.float32)
    norm = Normalizer.fit(x_train, eps=1e-6)
    assert float(norm.std[0].item()) == pytest.approx(1.0)
    assert float(norm.mask[0].item()) == pytest.approx(0.0)
    assert float(norm.mask[1].item()) == pytest.approx(1.0)
    x_test = torch.tensor([[1.0, 3.0]], dtype=torch.float32)
    z = norm.transform(x_test)
    assert float(z[0, 0].item()) == pytest.approx(0.0)
    assert float(z[0, 1].item()) == pytest.approx(0.0)


def _build_synthetic_fixture(root: Path) -> tuple[Path, Path, Path, Path]:
    actions = [
        {"id": 1, "living": 30, "standard": 0, "shift": 0},
        {"id": 2, "living": 0, "standard": -20, "shift": 0},
        {"id": 3, "living": 20, "standard": -10, "shift": 20},
    ]
    actions_path = root / "actions.json"
    _write_json(actions_path, actions)
    rows_dir = root / "rows"
    index = []
    specs = (
        [(f"tr-{i}", Split.TRAIN, "wing", 200.0 + i * 5.0) for i in range(6)]
        + [(f"dv-{i}", Split.DEV, "court", 210.0 + i * 5.0) for i in range(3)]
        + [(f"ts-{i}", Split.TEST, "bar", 220.0 + i * 5.0) for i in range(3)]
    )
    for hid, split, outline, liv_lux in specs:
        hdir = root / "houses" / hid
        _make_house(hdir, outline=outline, living_lux=liv_lux, private_rays=4)
        index.append({"id": hid, "dir": str(hdir), "split": split.value})
        if split is not Split.TEST:
            row = {
                "id": hid,
                "base": {"living": liv_lux, "privateRays": 4},
                "trials": [
                    {
                        "action": 1,
                        "ok": True,
                        "result": {"living": liv_lux * 1.4, "privateRays": 4},
                    },
                    {"action": 2, "ok": True, "result": {"living": liv_lux, "privateRays": 1}},
                    {"action": 3, "ok": False, "reason": "guard"},
                ],
            }
            _write_json(rows_dir / f"{hid}.json", row)
    index_path = root / "index.json"
    _write_json(index_path, index)
    cfg_path = root / "train.toml"
    cfg_path.write_text(
        Path("tools/hybrid/gf5/train.toml")
        .read_text(encoding="utf-8")
        .replace("epochs = 80", "epochs = 25")
        .replace("batch_size = 32", "batch_size = 6")
        .replace("seeds = [7821, 7822, 7823]", "seeds = [7821, 7822]"),
        encoding="utf-8",
    )
    return index_path, rows_dir, actions_path, cfg_path


def test_cli_dev_and_test_reproducible_without_test_rows(tmp_path: Path):
    index_path, rows_dir, actions_path, cfg_path = _build_synthetic_fixture(tmp_path)
    out_a = tmp_path / "out_a"
    out_b = tmp_path / "out_b"
    for out_dir in (out_a, out_b):
        main([
            "dev",
            "--index", str(index_path),
            "--rows", str(rows_dir),
            "--actions", str(actions_path),
            "--out", str(out_dir),
            "--config", str(cfg_path),
        ])
        main([
            "test",
            "--index", str(index_path),
            "--actions", str(actions_path),
            "--out", str(out_dir),
            "--config", str(cfg_path),
        ])
    dev_a = json.loads((out_a / "dev-policy.json").read_text(encoding="utf-8"))
    dev_b = json.loads((out_b / "dev-policy.json").read_text(encoding="utf-8"))
    pol_a = json.loads((out_a / "policy.json").read_text(encoding="utf-8"))
    pol_b = json.loads((out_b / "policy.json").read_text(encoding="utf-8"))
    assert dev_a == dev_b
    assert pol_a == pol_b
    assert len(dev_a) == 3 * 3 * 2
    assert len(pol_a) == 3 * 3 * 2
    assert {r["id"] for r in pol_a} == {"ts-0", "ts-1", "ts-2"}
    assert {r["method"] for r in pol_a} == {Method.MLP1.value, Method.MLP2.value}
    for rec in pol_a:
        assert sorted(rec["order"]) == [1, 2, 3]
        if rec["goal"] == "light":
            assert rec["order"][0] == 1
        elif rec["goal"] == "privacy":
            assert rec["order"][0] == 2


def test_load_targets_refuses_test_split(tmp_path: Path):
    with pytest.raises(ValueError, match="test split"):
        _load_targets([{"id": "ts-0", "split": Split.TEST.value}], [{"id": 1}], tmp_path)
