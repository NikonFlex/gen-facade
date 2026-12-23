"""Unit tests for GF9 fixed-order blind control (no real data access)."""

import copy

from tools.hybrid.gf9 import fixed, policy


def _make_base(lux=100.0, a=80.0, flags=None):
    return {
        "ok": True,
        "hash": "base-hash",
        "lux": lux,
        "a": a,
        "flags": [True] * 12 if flags is None else list(flags),
        "privateRays": 0,
        "outside": [],
        "main": "#f2f2ee",
        "trim": "#242629",
        "material": "plaster",
        "theme": 3,
        "mainShare": 0.9,
        "contrast": 0.5,
        "windows": 0,
        "finish": {"plaster": 0.0, "brick": 0.0, "wood": 0.0},
    }


def _geom_row(action, ok=True, lux=100.0, outside=()):
    if not ok:
        return {"action": dict(action), "result": {"ok": False, "reason": "blocked"}}
    return {
        "action": dict(action),
        "result": {
            "ok": True,
            "lux": lux,
            "a": 80.0,
            "outside": list(outside),
            "windows": 1,
        },
    }


def _paint_row(material, theme, ok=True, finish_score=0.0):
    if not ok:
        return {
            "action": dict(policy.GEOMETRY[0], material=material, theme=theme),
            "result": {"ok": False, "reason": "decor"},
        }
    return {
        "action": dict(policy.GEOMETRY[0], material=material, theme=theme),
        "result": {
            "ok": True,
            "finish": {m: (finish_score if m == material else 0.0) for m in policy.MATERIALS},
        },
    }


def _make_doc(house_id, base_lux=100.0, geom_map=None, paint_map=None):
    geom_map = geom_map or {}
    paint_map = paint_map or {}
    rows = []
    for g in policy.GEOMETRY[1:]:
        key = (g["dw"], g["up"], g["scope"])
        spec = geom_map.get(key, dict(ok=True, lux=base_lux, outside=()))
        rows.append(_geom_row(g, **spec))
    for p in policy.PAINT:
        key = (p["material"], p["theme"])
        spec = paint_map.get(key, dict(ok=True, finish_score=0.0))
        rows.append(_paint_row(p["material"], p["theme"], **spec))
    return {"id": house_id, "key": f"k-{house_id}", "base": _make_base(lux=base_lux), "rows": rows}


def test_choose_theme_prefers_full_then_mean_with_refusal_zero_then_first():
    # brick themes in PAINT order are 7, 33.
    docs_by_full = [
        _make_doc(
            "h1",
            paint_map={
                ("brick", 7): dict(finish_score=100.0),
                ("brick", 33): dict(finish_score=90.0),
            },
        ),
        _make_doc(
            "h2", paint_map={("brick", 7): dict(ok=False), ("brick", 33): dict(finish_score=90.0)}
        ),
    ]
    assert fixed.choose_theme(docs_by_full, "brick") == 7

    # With equal counts a refusal scores zero for the mean.
    docs_by_mean = [
        _make_doc(
            "h1",
            paint_map={
                ("brick", 7): dict(finish_score=80.0),
                ("brick", 33): dict(finish_score=50.0),
            },
        ),
        _make_doc(
            "h2", paint_map={("brick", 7): dict(ok=False), ("brick", 33): dict(finish_score=50.0)}
        ),
    ]
    assert fixed.choose_theme(docs_by_mean, "brick") == 33

    # Complete tie: first theme in PAINT order wins.
    docs_tie = [
        _make_doc(
            "h1",
            paint_map={
                ("wood", 17): dict(finish_score=100.0),
                ("wood", 20): dict(finish_score=100.0),
            },
        ),
    ]
    assert fixed.choose_theme(docs_tie, "wood") == 17


def test_choose_geometries_greedy_coverage_and_tiebreakers():
    g1 = (0, 10, 0)
    g2 = (0, 20, 0)
    g3 = (10, 0, 0)
    g4 = (10, 0, 1)
    default_bad = {
        (g["dw"], g["up"], g["scope"]): dict(ok=False)
        for g in policy.GEOMETRY[1:]
        if (g["dw"], g["up"], g["scope"]) not in {g1, g2, g3, g4}
    }
    docs = [
        _make_doc(
            "h1",
            base_lux=100.0,
            geom_map={
                **default_bad,
                g1: dict(lux=105.0, outside=()),
                g2: dict(lux=104.0, outside=()),
                g3: dict(lux=103.0, outside=("r2",)),
                g4: dict(lux=103.0, outside=()),
            },
        ),
        _make_doc(
            "h2",
            base_lux=100.0,
            geom_map={
                **default_bad,
                g1: dict(lux=100.0, outside=()),
                g2: dict(lux=105.0, outside=()),
                g3: dict(lux=103.0, outside=()),
                g4: dict(lux=103.0, outside=()),
            },
        ),
        _make_doc(
            "h3",
            base_lux=100.0,
            geom_map={
                **default_bad,
                g1: dict(lux=100.0, outside=()),
                g2: dict(lux=100.0, outside=()),
                g3: dict(lux=103.0, outside=()),
                g4: dict(lux=103.0, outside=()),
            },
        ),
        _make_doc(
            "h4",
            base_lux=100.0,
            geom_map={
                **default_bad,
                g1: dict(lux=105.0, outside=()),
                g2: dict(lux=100.0, outside=()),
                g3: dict(lux=100.0, outside=()),
                g4: dict(lux=100.0, outside=()),
            },
        ),
    ]
    job = dict(goal=5, material="plaster", locked=False)
    chosen = fixed.choose_geometries(docs, job)
    assert len(chosen) == policy.BUDGET
    # Step 1: g1 solves 2 houses (h1, h4), g2 solves only 1 (h2).
    assert (chosen[0]["dw"], chosen[0]["up"], chosen[0]["scope"]) == g1
    # Step 2: g2 solves h2.
    assert (chosen[1]["dw"], chosen[1]["up"], chosen[1]["scope"]) == g2
    # g4 has the same gain as g3 with fewer affected rooms.
    assert (chosen[2]["dw"], chosen[2]["up"], chosen[2]["scope"]) == g4
    assert len({(g["dw"], g["up"], g["scope"]) for g in chosen}) == policy.BUDGET


def test_choose_geometries_locked_uses_only_scope_zero():
    docs = [
        _make_doc(
            "h1",
            base_lux=100.0,
            geom_map={(30, 30, 1): dict(lux=200.0, outside=("r9",))},
        ),
    ]
    job = dict(goal=5, material="brick", locked=True)
    chosen = fixed.choose_geometries(docs, job)
    assert len(chosen) == policy.BUDGET
    assert all(g["scope"] == 0 for g in chosen)


def test_plan_orders_produces_valid_orders_for_all_10_requests():
    docs = [_make_doc("h1"), _make_doc("h2")]
    plans = fixed.plan_orders(docs)
    assert len(plans) == len(policy.requests())
    for entry, expected_job in zip(plans, policy.requests(), strict=True):
        assert entry["job"] == expected_job
        policy.validate(entry["order"], expected_job)


def test_build_report_uses_pick_and_paired_net_vs_fixed():
    base = _make_base(lux=100.0)
    # Simulate 2 houses across 10 requests with minimal valid records.
    all_jobs = policy.requests()
    plans = [
        dict(
            job=j,
            order=[
                dict(
                    g,
                    material=j["material"],
                    theme=3
                    if j["material"] == "plaster"
                    else (7 if j["material"] == "brick" else 17),
                )
                for g in [g for g in policy.GEOMETRY[1:] if not j["locked"] or g["scope"] == 0][
                    : policy.BUDGET
                ]
            ],
        )
        for j in all_jobs
    ]

    def ok_full(m):
        return dict(
            base,
            hash="h-ok",
            lux=120.0,
            windows=1,
            finish={k: (100.0 if k == m else 0.0) for k in policy.MATERIALS},
        )

    def ok_partial(m):
        return dict(
            base,
            hash="h-part",
            lux=101.0,
            windows=1,
            finish={k: (50.0 if k == m else 0.0) for k in policy.MATERIALS},
        )

    test_docs = [_make_doc("t1"), _make_doc("t2")]
    fixed_records = {}
    selected = []
    for doc in test_docs:
        traces = []
        for idx, j in enumerate(all_jobs, 1):
            if doc["id"] == "t1" and idx == 1:
                traces.append([ok_full(j["material"])])
            else:
                traces.append([ok_partial(j["material"]) for _ in range(policy.BUDGET)])
            net_pick = {
                "s": 100.0 if (doc["id"] == "t2" and idx == 1) else 30.0,
                "a": 80.0,
                "light": 100.0 if (doc["id"] == "t2" and idx == 1) else 10.0,
                "finish": 100.0 if (doc["id"] == "t2" and idx == 1) else 50.0,
                "outside": 0,
                "windows": 1,
                "raw": plans[idx - 1]["order"][0],
                "first": doc["id"] == "t2" and idx == 1,
                "attempts": ["a1"] * (1 if (doc["id"] == "t2" and idx == 1) else 4),
                "refusals": [],
            }
            selected.append(
                {
                    "id": f"{doc['id']}/{idx}",
                    "methods": {"net": copy.deepcopy(net_pick), "base": {"a": 80.0}},
                }
            )
        fixed_records[doc["id"]] = {"id": doc["id"], "traces": traces, "unique": 4, "reused": 1}

    report = fixed.build_report(test_docs, plans, fixed_records, selected)
    assert report["method"] == "fixed"
    assert report["summary"]["full"] == 1
    assert report["summary"]["total"] == 20
    assert report["summary"]["first"] == 1
    assert report["net"]["full"] == 1
    assert report["pair"]["wins"] == 1
    assert report["pair"]["losses"] == 1
    assert report["pair"]["houses_up"] == 1
    assert report["pair"]["houses_down"] == 1
    assert report["unique"] == 8
    assert report["reused"] == 2
    assert len(report["requests"]) == len(all_jobs)


def test_fixed_choices_survive_export():
    docs = [_make_doc("h1")]
    plans = fixed.plan_orders(docs)
    refusal = {"ok": False, "reason": "blocked"}
    record = {"id": "h1", "traces": [[refusal] * 4 for _ in plans]}
    rows = fixed.choices(docs, plans, {"h1": record})
    assert len(rows) == 10
    assert rows["h1/1"]["hash"] == "base-hash"
    assert rows["h1/1"]["raw"] is None
