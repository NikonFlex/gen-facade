"""Синтетический прогон gf#718, evaluation: Опыт с оценками людей."""

import json
from collections import Counter

import numpy
import pytest
from pydantic import ValidationError

from facadebench import CHECKS, Status
from genfacade.metrics import human_study
from genfacade.metrics.human_study import Choice, PairKind

HOUSES = [f"synthetic-{i}" for i in range(64)]


@pytest.mark.parametrize("size", [16, 24])
def test_blocks(size):
    panel = human_study.panel(HOUSES, size)
    assert panel == human_study.panel(HOUSES[::-1], size)
    assert len(panel) == size
    pairs = Counter()
    for slot, shows in panel.items():
        assert len(shows) == 54
        assert {x.role for x in shows} == {list(human_study.Role)[slot % 3]}
        base = [x for x in shows if x.kind is PairKind.BASE]
        assert len({x.house for x in base}) == len(base) == 48
        assert Counter((x.condition, x.anchor_left) for x in base) == {
            (j, side): 3 for j in range(8) for side in (True, False)
        }
        for x in base:
            assert (x.index + x.condition) % 8 == slot // (size // 8)
            pairs[x.house, x.condition] += 1
        repeats = [x for x in shows[27:] if x.kind is PairKind.REPEAT]
        assert len(repeats) == 2
        for x in repeats:
            original = shows[x.original]
            assert x.original < 27 and original.kind is PairKind.BASE
            assert x.anchor_left != original.anchor_left
            assert x.house == original.house and x.condition == original.condition
        assert sum(x.kind is PairKind.ATTENTION for x in shows) == 4
    assert len(pairs) == 384 and set(pairs.values()) == {size // 8}


def test_form():
    with pytest.raises(ValidationError):
        human_study.Response(choice=Choice.LEFT, left_good=False)
    with pytest.raises(ValidationError):
        human_study.Response(choice=Choice.TIE, left_good="no", right_good=True)


def answer(show, slot):
    anchor = Choice.LEFT if show.anchor_left else Choice.RIGHT
    other = Choice.RIGHT if show.anchor_left else Choice.LEFT
    if show.kind is PairKind.ATTENTION:
        return human_study.Response(choice=anchor, left_good=show.anchor_left,
                                    right_good=not show.anchor_left)
    i = show.index
    j = human_study.METHODS.index(show.sheets[1][2]) - 1
    pick = (other, anchor, Choice.TIE, other, anchor, other, other)[(i + j + slot % 3) % 7]
    good = [i % 2 == 0, (i + j + 1) % 2 == 0]
    left, right = good if show.anchor_left else good[::-1]
    return human_study.Response(choice=pick, left_good=left, right_good=right)


def profiles(panel):
    reports = {}
    base = (x for shows in panel.values() for x in shows if x.kind is PairKind.BASE)
    for show in {x.house: x for x in base}.values():
        for mode in human_study.MODES:
            for k, method in enumerate(human_study.METHODS):
                good = (show.index + k) % 2 == 0
                status = Status.PASS if good else Status.FAIL
                checks = {
                    c.id: dict(status=status)
                    if c.hard or c.group in ("details", "entrance")
                    else dict(status=Status.INFO, value=0.5)
                    for c in CHECKS
                }
                checks["window_count"] = dict(status=Status.INFO, value=int(not good) + k * 0.1)
                checks["roof_pitch"] = dict(status=Status.INFO, value=20)
                checks["window_floor_coverage"] = dict(status=status, value=float(not good))
                checks["task_sides"] = dict(status=Status.UNKNOWN)
                reports[show.house, mode, method] = dict(
                    profile="facadebench/0.2.1", status=status, checks=checks
                )
    return reports


def synthetic(size=24):
    panel = human_study.panel(HOUSES, size)
    votes = {s: [answer(x, s) for x in shows] for s, shows in panel.items()}
    return panel, votes, profiles(panel)


@pytest.mark.slow
def test_dry_run():
    panel, votes, reports = synthetic()
    result = human_study.analyze_panel(panel, votes, reports)
    json.dumps(result, allow_nan=False)
    assert result["iterations"] == 10000 and result["accepted"] == 24
    for mode in result["modes"].values():
        assert sum(mode["gpt"].values()) == 144
        assert mode["effect"]["estimate"] == pytest.approx(
            (mode["gpt"]["wins"] - mode["gpt"]["losses"]) / 288
        )
        assert len(mode["sensitivity"]) == 8 and len(mode["roles"]) == 3
        assert len(mode["strengths"]) == 5 and mode["nu"] > 0
        assert mode["alpha"]["good"] == 1
        assert mode["overall"]["auc"]["ci"] == [1, 1]
        assert mode["overall"]["supported"]
        assert len(mode["rows"]) == len(mode["method_ranks"]) == 47
        rows = mode["rows"]
        assert rows["window_count"]["auc"] == 0
        assert rows["window_floor_coverage"]["rho"] == pytest.approx(-1)
        assert rows["roof_pitch"]["rho"] is None
        assert rows["task_sides"]["missing"] == {"UNKNOWN": 240}
        assert rows["min_windows"]["p"] == pytest.approx(1 / 10001)
        assert rows["min_windows"]["holm"] > rows["min_windows"]["p"]
        assert "completeness" in mode["groups"]
        assert mode["groups"]["windows"]["info"]["count"] == 1
        assert mode["method_ranks"]["window_count"]["n"] == 48


def test_admission():
    panel, votes, reports = synthetic(16)
    for slot in (0, 1):
        controls = [i for i, x in enumerate(panel[slot]) if x.kind is PairKind.ATTENTION]
        for i in controls[: 2 - slot]:
            votes[slot][i] = votes[slot][i].model_copy(update={"choice": Choice.TIE})
    votes[2].pop()
    pos = next(i for i, x in enumerate(panel[3]) if x.kind is PairKind.BASE)
    votes[3][pos] = human_study.Skip.REFUSED
    reports.pop(next(iter(reports)))
    result = human_study.analyze_panel(panel, votes, reports, 50)
    assert result["accepted"] == 13
    assert not result["quality"][1]["accepted"]
    assert result["quality"][3]["refused"] == 1
    assert result["quality"][1]["repeat_agreement"] == 1
    for mode in result["modes"].values():
        assert mode["overall"]["n_auc"] <= 48
        assert mode["overall"]["auc"]["estimate"] == 1


def test_davidson_star():
    from genfacade.metrics import panel_stats

    counts = numpy.array([[[4, 2, 1]], [[3, 0, 1]], [[0, 4, 0]], [[0, 0, 0]]])
    strengths, nu = panel_stats.davidson(counts)
    assert strengths[:2, 0] == pytest.approx([4, 3])
    assert nu[:2] == pytest.approx([1, 0])
    assert numpy.isnan(strengths[2:]).all()


def test_unavailable_and_repeats():
    panel, votes, reports = synthetic()
    slot = 0
    pos = next(i for i, x in enumerate(panel[slot]) if x.kind is PairKind.REPEAT)
    vote = votes[slot][pos]
    changed = Choice.LEFT if vote.choice is Choice.TIE else Choice.TIE
    votes[slot][pos] = vote.model_copy(update={"choice": changed})
    key = next(x.sheets[1] for x in panel[slot] if x.condition == 0)
    missing = {key: human_study.Skip.UNREADABLE}
    report = human_study.analyze_panel(panel, votes, reports, 10, unavailable=missing)
    assert report["quality"][slot]["repeat_agreement"] == 0.5
    assert report["accepted"] == 24
    mode = report["modes"][key[1]]
    assert mode["coverage"]["gpt"]["unreadable"] == 3
    assert mode["coverage"]["anchor"]["partner_missing"] == 3
    assert sum(mode["gpt"].values()) == 141
    assert mode["rows"]["min_windows"]["missing_auc"]["no_votes"] == 1
    assert mode["method_ranks"]["window_count"]["n"] == 47


def test_empty_and_invalid_input():
    with pytest.raises(human_study.StudyError):
        human_study.panel(HOUSES, 10)
    with pytest.raises(human_study.StudyError):
        human_study.analyze_panel({}, {}, {}, 5)
    schedule = human_study.panel(HOUSES)
    result = human_study.analyze_panel(schedule, {}, {}, 5)
    for mode in result["modes"].values():
        assert mode["overall"]["auc"]["undefined"] == 5
        assert mode["effect"]["estimate"] is None
        assert mode["strengths"]["gpt"]["undefined"] == 5
        assert mode["groups"]["windows"]["info"]["count"] == 0
    with pytest.raises(human_study.StudyError):
        human_study.panel(HOUSES[:47])
    with pytest.raises(human_study.StudyError):
        human_study.analyze_panel(schedule, {24: []}, {}, 5)
    with pytest.raises(human_study.StudyError):
        human_study.analyze_panel(schedule, {}, {}, 0)
    with pytest.raises(ValidationError):
        human_study.analyze_panel(schedule, {0: [{"choice": "left"}]}, {}, 5)
    reports = profiles(schedule)
    next(iter(reports.values()))["profile"] = "facadebench/0.1.0"
    with pytest.raises(human_study.StudyError):
        human_study.analyze_panel(schedule, {}, reports, 5)


def test_sampling_and_holm():
    from genfacade.metrics import panel_stats

    weights = panel_stats.weights(100)
    expected = numpy.random.default_rng(713).integers(48, size=(100, 48))
    assert numpy.array_equal(weights[1:], [numpy.bincount(row, minlength=48) for row in expected])
    counts = numpy.zeros((48, 4, 3), int)
    counts[:24, 0, 0] = 1
    counts[24:, 0, 2] = 3
    result = panel_stats.method_table(counts, weights)
    assert result["effect"]["estimate"] == 0
    assert result["effect"]["ci"] == pytest.approx(
        numpy.quantile((expected < 24).mean(axis=1) - 0.5, [0.025, 0.975])
    )
    tests = [dict(p=p) for p in [0.03, 0.01, 0.04, None]]
    panel_stats.holm(tests)
    assert [r.get("holm") for r in tests] == [0.06, 0.03, 0.06, None]


def test_majority_and_stratification():
    panel, votes, reports = synthetic()
    house = next(x.house for x in panel[0] if x.condition == 0)
    # Ровно половина из 12 голосов за якорь. Доля остаётся, бинарная цель нет.
    for slot, shows in panel.items():
        for pos, show in enumerate(shows):
            if show.kind is PairKind.BASE and show.house == house and show.condition < 4:
                side = "left_good" if show.anchor_left else "right_good"
                votes[slot][pos] = votes[slot][pos].model_copy(update={side: show.condition < 2})
    for (_, _, method), report in reports.items():
        row = report["checks"]["roof_pitch"]
        row.update(value=human_study.METHODS.index(method) * 10, status=Status.FAIL)
        report["checks"]["task_sides"]["status"] = Status.NOT_APPLICABLE
    result = human_study.analyze_panel(panel, votes, reports, 25)
    mode = result["modes"][human_study.MODES[0]]
    assert mode["rows"]["min_windows"]["n_auc"] == 239
    assert mode["rows"]["min_windows"]["n"] == 240
    assert mode["rows"]["task_sides"]["missing"] == {"NOT_APPLICABLE": 240}
    assert mode["method_ranks"]["roof_pitch"]["ranks"]["random"] == 1
    assert mode["method_ranks"]["roof_pitch"]["p"] is not None
    assert mode["overall"]["missing"]["no_majority"] == 1


def test_null_with_no_exchangeable_targets():
    from genfacade.metrics import panel_agreement

    assert panel_agreement._permutations((0, 0, 1, 1), (1.0, 1.0, 2.0, 2.0), 50) is None
    assert human_study.krippendorff_alpha({0: {0: True, 1: True}}, constant=None) is None


@pytest.mark.parametrize(("size", "houses"), [(9, 24), (12, 32)])
def test_small_panel(size, houses):
    with pytest.raises(human_study.StudyError):
        human_study.panel(HOUSES[:houses - 1], size)
    schedule, votes, reports = synthetic(size)
    assert schedule == human_study.panel(HOUSES[::-1], size)
    pairs, sheets = Counter(), Counter()
    for slot, shows in schedule.items():
        assert len(shows) == 54
        assert sum(x.kind is PairKind.ATTENTION for x in shows) == 4
        assert sum(x.kind is PairKind.REPEAT for x in shows[27:]) == 2
        base = [x for x in shows if x.kind is PairKind.BASE]
        assert Counter((x.condition, x.anchor_left) for x in base) == {
            (j, side): 4 for j in range(6) for side in (True, False)
        }
        for x in base:
            assert (x.index + x.condition) % (size // 3) == slot // 3
            pairs[tuple(x.sheets)] += 1
        sheets.update({sheet for x in base for sheet in x.sheets})
    assert len(pairs) == houses * 6 and set(pairs.values()) == {3}
    assert len(sheets) == houses * 8 and min(sheets.values()) == 3
    result = human_study.analyze_panel(schedule, votes, reports)
    json.dumps(result, allow_nan=False)
    assert result["accepted"] == size and len(result["modes"]) == 2
    for mode in result["modes"].values():
        assert mode["overall"]["n_auc"] == houses * 4
        assert mode["overall"]["auc"]["ci"] == [1, 1]
        assert len(mode["rows"]) == len(mode["method_ranks"]) == 47
        assert mode["method_ranks"]["window_count"]["n"] == houses
        assert mode["rows"]["min_windows"]["n_auc"] == houses * 4
        assert set(mode["strengths"]) == {"anchor", "gpt", "manual", "raster"}
        assert all(row["ci"] for row in mode["strengths"].values())
        assert mode["nu"] > 0 and len(mode["sensitivity"]) == size // 3
        assert mode["alpha"]["good"] == 1 and mode["alpha"]["choices"] is not None
        assert len(mode["roles"]) == 3 and mode["groups"]["windows"]


def test_separation_and_refusal():
    panel, votes, reports = synthetic(12)
    for slot, shows in panel.items():
        for show, vote in zip(shows, votes[slot], strict=True):
            if show.kind is PairKind.BASE and show.sheets[1][2] == "raster":
                vote.choice = show.anchor
    key = next(x.sheets[1] for x in panel[0] if x.condition == 0)
    result = human_study.analyze_panel(panel, votes, reports, 10,
                                       unavailable={key: human_study.Skip.REFUSED})
    mode = result["modes"][key[1]]
    assert 0 < mode["strengths"]["raster"]["estimate"] < 1
    assert all(r["strength_ranks"] and r["holm"] is None for r in mode["method_ranks"].values())
    assert mode["method_ranks"]["window_count"]["p"] is not None
    assert mode["non-raster"]["n_auc"] == 95
    assert mode["within_method"]["raster"]["n_auc"] == 32
    assert mode["overall"]["n_auc"] == 127
    assert sum(mode["conditional"]["gpt"].values()) == 93
    assert mode["itt"]["gpt"]["losses"] == mode["conditional"]["gpt"]["losses"] + 3
    json.dumps(result, allow_nan=False)


def test_control_verdicts():
    panel, votes, reports = synthetic(9)
    for slot, field in enumerate(("left_good", "right_good")):
        i = next(i for i, x in enumerate(panel[slot]) if x.kind is PairKind.ATTENTION)
        answer = votes[slot][i]
        setattr(answer, field, not getattr(answer, field))
    assert human_study.analyze_panel(panel, votes, reports, 2)["accepted"] == 7
