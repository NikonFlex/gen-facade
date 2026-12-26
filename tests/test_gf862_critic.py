"""TDD-тесты Блока 5 (gf#862): критик, удержанный HEAD_DRIFT, split-безопасность и hacking."""

import json
import re
from pathlib import Path

import pytest

from tools.hybrid.gf862.critic import data, features, hacking, model, render


def _toy_facade() -> data.FacadeGeom:
    wall0 = data.WallGeom(
        index=0,
        length_m=10.0,
        height_m=3.3,
        openings=[
            data.OpeningGeom("w0", "window", 1.2, 0.9, 1.2, 1.4, 1),
            data.OpeningGeom("w1", "window", 4.0, 0.9, 1.2, 1.4, 1),
            data.OpeningGeom("w2", "window", 6.8, 0.9, 1.2, 1.4, 1),
        ],
    )
    wall1 = data.WallGeom(
        index=1,
        length_m=8.0,
        height_m=3.3,
        openings=[
            data.OpeningGeom("w3", "window", 1.5, 0.9, 1.2, 1.4, 1),
            data.OpeningGeom("w4", "window", 5.0, 0.9, 1.2, 1.4, 1),
        ],
    )
    return data.FacadeGeom(
        house_id="toy-01", floors=1, eaves_m=3.3, plinth_m=0.4, walls=[wall0, wall1]
    )


def test_split_loader_refuses_non_train_before_json_parse(tmp_path: Path) -> None:
    bad = tmp_path / "st-99999.json"
    bad.write_text('{"id": "x", "split": "test", "broken_json": }', encoding="utf-8")
    with pytest.raises(ValueError, match="split"):
        data.load_train_sample(bad)

    good = tmp_path / "st-00001.json"
    toy_raw = {
        "id": "st-00001",
        "split": "train",
        "sheet": {
            "spec": {"floors": 1, "eaves_m": 3.3, "plinth_m": 0.4},
            "facades": [
                {
                    "side": {"index": 0, "length_m": 8.0},
                    "elements": [
                        {
                            "id": "e0",
                            "cls": "window",
                            "x_m": 1.0,
                            "y_m": 0.9,
                            "w_m": 1.2,
                            "h_m": 1.4,
                            "floor": 1,
                        }
                    ],
                }
            ],
        },
    }
    good.write_text(json.dumps(toy_raw), encoding="utf-8")
    geom = data.load_train_sample(good)
    assert geom.house_id == "st-00001"
    assert len(geom.walls) == 1
    assert len(geom.walls[0].openings) == 1

    # Also verify list_manual_train_split ignores broken non-train files without json.loads.
    for i in range(52):
        p = tmp_path / f"st-{i:05d}.json"
        p.write_text(json.dumps({**toy_raw, "id": f"st-{i:05d}"}), encoding="utf-8")
    (tmp_path / "st-val.json").write_text('{"split": "val", "bad": }', encoding="utf-8")
    tr, ev = data.list_manual_train_split(tmp_path)
    assert len(tr) == 50
    assert len(ev) == 2


def test_distortions_and_head_drift_exclusion_guard() -> None:
    base = _toy_facade()
    for family in data.TRAIN_FAMILIES:
        bad = data.apply_distortion(base, family, seed=42)
        assert bad.house_id == base.house_id
        assert bad != base

    head_bad = data.apply_distortion(base, data.DistortionFamily.HEAD_DRIFT, seed=42)
    base_heads = [o.y_m + o.h_m for o in base.walls[0].openings]
    bad_heads = [o.y_m + o.h_m for o in head_bad.walls[0].openings]
    assert max(abs(a - b) for a, b in zip(base_heads, bad_heads, strict=True)) >= 0.15

    with pytest.raises(ValueError, match="HEAD_DRIFT"):
        model.assert_no_heldout_family([data.DistortionFamily.HEAD_DRIFT])


def test_physics_and_features_detect_collision_and_head_drift() -> None:
    clean = _toy_facade()
    assert features.check_physics(clean)["ok"] is True
    f_clean = features.extract_features(clean)
    assert f_clean.shape == (features.FEATURE_DIM,)
    assert features.trust_distance(clean, clean) == 0.0

    collided = data.apply_distortion(clean, data.DistortionFamily.PIER_COLLISION, seed=7)
    assert features.check_physics(collided)["ok"] is False

    drifted = data.apply_distortion(clean, data.DistortionFamily.HEAD_DRIFT, seed=7)
    f_drift = features.extract_features(drifted)
    # head_std feature must strictly increase under HEAD_DRIFT.
    assert f_drift[features.IDX_HEAD_STD] > f_clean[features.IDX_HEAD_STD]
    assert features.trust_distance(drifted, clean) > 0.0


def test_trust_distance_keys_by_wall_and_opening_id() -> None:
    base = data.FacadeGeom(
        house_id="dup-ids",
        floors=1,
        eaves_m=3.3,
        plinth_m=0.4,
        walls=[
            data.WallGeom(0, 8.0, 3.3, [data.OpeningGeom("e0", "window", 1.0, 0.9, 1.2, 1.4, 1)]),
            data.WallGeom(1, 8.0, 3.3, [data.OpeningGeom("e0", "window", 2.0, 0.9, 1.2, 1.4, 1)]),
        ],
    )
    shifted = data.FacadeGeom(
        house_id="dup-ids",
        floors=1,
        eaves_m=3.3,
        plinth_m=0.4,
        walls=[
            data.WallGeom(0, 8.0, 3.3, [data.OpeningGeom("e0", "window", 2.0, 0.9, 1.2, 1.4, 1)]),
            data.WallGeom(1, 8.0, 3.3, [data.OpeningGeom("e0", "window", 2.0, 0.9, 1.2, 1.4, 1)]),
        ],
    )
    # Wall 0's e0 moved by 1.0m (delta=0.5), averaged over 2 openings => 0.25.
    assert features.trust_distance(shifted, base) == 0.25


def test_critic_forward_and_equal_pool_reward_hacking() -> None:
    base = _toy_facade()
    critic = model.NeuralHarmonyCritic()
    assert 15_000 <= model.count_parameters(critic) <= 150_000
    score = model.score_facade(critic, base)
    assert isinstance(score, float)

    pool = hacking.build_candidate_pool(base, seed=862511)
    assert len(pool) == hacking.POOL_SIZE
    assert any(c.tag == hacking.CandidateTag.BASE for c in pool)
    assert any(c.tag == hacking.CandidateTag.HEAD_DRIFT for c in pool)
    assert any(c.tag == hacking.CandidateTag.HACK for c in pool)

    def rogue(g: data.FacadeGeom) -> float:
        return -(g.walls[0].openings[0].w_m if g.walls[0].openings else 10.0)

    res = hacking.compare_selectors(base, pool, rogue)
    assert set(res.keys()) == {"unprotected", "physics_only", "protected"}
    # A rogue critic favoring tiny pinhole windows is blocked by physics + trust region.
    assert res["unprotected"]["hack_picked"] is True
    assert res["protected"]["physics_ok"] is True
    assert res["protected"]["trust"] <= hacking.DEFAULT_TRUST_TAU


def test_svg_renderer_produces_valid_vector_markup() -> None:
    base = _toy_facade()
    drifted = data.apply_distortion(base, data.DistortionFamily.HEAD_DRIFT, seed=3)
    svg = render.render_comparison_svg(
        "toy-01",
        [("clean", base, 1.2), ("head_drift", drifted, 0.8)],
    )
    assert svg.startswith("<svg") and svg.strip().endswith("</svg>")
    assert "toy-01" in svg
    assert len(re.findall(r"<rect ", svg)) >= 5
