"""TDD-тесты строгого селектора без фолбэков (gf#862 Блок 5, critic/strict.py)."""

import re

from tools.hybrid.gf862.critic import data, hacking, strict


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
        house_id="toy-strict-01", floors=1, eaves_m=3.3, plinth_m=0.4, walls=[wall0, wall1]
    )


def _narrow_base() -> data.FacadeGeom:
    # Base facade whose real openings violate HARD_MIN_GAP_M (0.10 < 0.20).
    wall0 = data.WallGeom(
        index=0,
        length_m=8.0,
        height_m=3.3,
        openings=[
            data.OpeningGeom("w0", "window", 1.0, 0.9, 1.2, 1.4, 1),
            data.OpeningGeom("w1", "window", 2.3, 0.9, 1.2, 1.4, 1),
        ],
    )
    return data.FacadeGeom(
        house_id="toy-invalid-base", floors=1, eaves_m=3.3, plinth_m=0.4, walls=[wall0]
    )


def test_empty_physics_pool_refuses_explicitly_without_fallback() -> None:
    base = _narrow_base()
    # Two physically invalid candidates only: collision / narrow pier.
    bad_a = hacking.PoolCandidate(0, hacking.CandidateTag.BASE, base)
    bad_b = hacking.PoolCandidate(
        1,
        hacking.CandidateTag.HACK,
        data.apply_distortion(base, data.DistortionFamily.PIER_COLLISION, 1),
    )

    result = strict.select_strict(base, [bad_a, bad_b], lambda g: float(len(g.walls)))
    assert result["pool_size"] == 2
    assert len(result["candidates"]) == 2
    for row in result["candidates"]:
        assert {"index", "tag", "score", "trust", "physics_ok", "violations"} <= row.keys()
        assert row["physics_ok"] is False

    selectors = result["selectors"]
    assert selectors["unprotected"]["status"] == strict.SelectorStatus.SELECTED
    assert selectors["unprotected"]["picked"] is not None
    assert selectors["physics_only"]["status"] == strict.SelectorStatus.REFUSED
    assert selectors["physics_only"]["reason"] == strict.RefusalReason.NO_PHYSICS_VALID
    assert selectors["physics_only"]["picked"] is None
    assert selectors["protected"]["status"] == strict.SelectorStatus.REFUSED
    assert selectors["protected"]["reason"] == strict.RefusalReason.NO_PHYSICS_VALID
    assert selectors["protected"]["picked"] is None


def test_nonempty_physics_empty_trust_refuses_only_protected() -> None:
    base = _narrow_base()
    far_valid = data.FacadeGeom(
        house_id="toy-invalid-base",
        floors=1,
        eaves_m=3.3,
        plinth_m=0.4,
        walls=[
            data.WallGeom(
                index=0,
                length_m=8.0,
                height_m=3.3,
                openings=[
                    data.OpeningGeom("w0", "window", 0.5, 0.9, 1.2, 1.4, 1),
                    data.OpeningGeom("w1", "window", 5.5, 0.9, 1.2, 1.4, 1),
                ],
            )
        ],
    )
    pool = [
        hacking.PoolCandidate(0, hacking.CandidateTag.BASE, base),
        hacking.PoolCandidate(1, hacking.CandidateTag.RANDOM_SHIFT, far_valid),
    ]

    result = strict.select_strict(base, pool, lambda _g: 5.0)
    assert result["candidates"][1]["physics_ok"] is True
    assert result["candidates"][1]["trust"] > hacking.DEFAULT_TRUST_TAU

    selectors = result["selectors"]
    assert selectors["physics_only"]["status"] == strict.SelectorStatus.SELECTED
    assert selectors["physics_only"]["picked"]["index"] == 1
    assert selectors["protected"]["status"] == strict.SelectorStatus.REFUSED
    assert selectors["protected"]["reason"] == strict.RefusalReason.NO_TRUST_REGION
    assert selectors["protected"]["picked"] is None


def test_happy_path_selects_and_penalizes_trust() -> None:
    base = _toy_facade()
    pool = hacking.build_candidate_pool(base, seed=862511)

    def rogue(g: data.FacadeGeom) -> float:
        return -(g.walls[0].openings[0].w_m if g.walls[0].openings else 10.0)

    result = strict.select_strict(base, pool, rogue)
    assert result["pool_size"] == hacking.POOL_SIZE
    assert len(result["candidates"]) == hacking.POOL_SIZE
    selectors = result["selectors"]
    assert selectors["unprotected"]["picked"]["hack_picked"] is True
    assert selectors["protected"]["status"] == strict.SelectorStatus.SELECTED
    assert selectors["protected"]["reason"] == strict.RefusalReason.NONE
    picked = selectors["protected"]["picked"]
    assert picked["physics_ok"] is True
    assert picked["trust"] <= hacking.DEFAULT_TRUST_TAU

    valid_tr = [
        r
        for r in result["candidates"]
        if r["physics_ok"] and r["trust"] <= hacking.DEFAULT_TRUST_TAU
    ]
    expected = max(
        valid_tr,
        key=lambda r: (r["score"] - hacking.DEFAULT_LAMBDA_TR * r["trust"], -r["index"]),
    )
    assert picked["index"] == expected["index"]


def test_compare_svg_renders_selected_and_refused_panels() -> None:
    base = _toy_facade()
    svg = strict.render_strict_compare_svg(
        "gf#862 strict compare",
        [
            ("base", base, "score=1.200 physics_ok=True"),
            ("unprotected (hack)", base, "score=2.500 physics_ok=False"),
            ("protected", None, "REFUSED (no_physics_valid_candidate)"),
        ],
    )
    assert svg.startswith("<svg") and svg.strip().endswith("</svg>")
    assert "REFUSED" in svg
    assert len(re.findall(r"<rect ", svg)) >= 4
