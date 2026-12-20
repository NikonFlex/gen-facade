"""F30. Выделение рамок по линиям вида независимо от списка проёмов."""
import pytest

from tools.hybrid.fresh import facades


def test_nested_frame_reversed_segments_and_orphan():
    edges = [(10, 10, 40, 10), (10, 70, 10, 10), (40, 70, 40, 10),
             (37, 13, 13, 13), (13, 13, 13, 67), (37, 67, 37, 13), (50, 0, 50, 55)]
    assert facades.frames(edges) == [[(10, 10, 40, 70), (13, 13, 37, 67)]]
    assert facades.frames(edges[1:]) == [[(13, 13, 37, 67)]]


def test_missing_extra_and_ambiguous_never_silently_matched():
    refs = {'A': (0, 1, 900, 1999), 'B': (2000, 0, 2750, 2500)}
    a = (-70, -69, 970, 2069)
    b = (3000, 0, 4000, 2000)
    assert facades.match(refs, [a, b]) == dict(
        pairs={"A": 0}, missing=["B"], extra=[1], ambiguous=[]
    )
    assert facades.match(refs, [a, a])['ambiguous'] == ['A']
    assert facades.match({'A': a, 'B': a}, [a])['pairs'] == {}


def test_mirrored_view_and_datum_shift():
    edges = (100., 20., 200., 150.)
    rec = facades.convert(edges, dict(centre=160., floor=152., length=6000))
    assert rec[0] < 3000 < rec[2] and rec[3] > rec[1] > 0
    assert facades.mirror(facades.mirror(rec, 6000), 6000) == pytest.approx(rec, abs=1e-10)
    assert facades.residual(rec, rec)['iou'] == 1


def test_centred_match_depends_on_reference_even_at_same_threshold():
    suggested = (0, 900, 900, 2100)
    assert facades.residual((20, 520, 880, 2480), suggested)['iou'] > .5
    assert facades.residual((-70, 430, 970, 2570), suggested)['iou'] < .5


def test_audit_summary_separates_controls():
    import json
    from pathlib import Path

    data = json.loads(Path('docs/hybrid/facade-check.json').read_text())
    for key, n, outer in [('lev2', 10, 1), ('lev3', 5, 0)]:
        summary = facades.summary(data[key]['sides'])
        assert summary['windows'] == n
        assert summary['fixed_outer']['at50'] == outer
        assert summary['fixed_inner']['at50'] == n
        assert summary['outer']['at75'] == summary['inner']['at75'] == n
        assert summary['outer']['at90'] == 0
        assert summary['inner']['at90'] == n
        assert summary['fixed_outer']['at75'] == summary['fixed_inner']['at75'] == 0
        assert max(summary['axis_max_mm'], summary['width_delta_max_mm']) < 1
        for side in data[key]['sides'].values():
            match = side['match']
            assert not (match['extra'] or match['missing'] or match['ambiguous'])


def test_reversed_assignment_is_not_always_identifiable():
    import json
    from pathlib import Path

    data = json.loads(Path('docs/hybrid/facade-check.json').read_text())
    for key in ('lev2', 'lev3'):
        sides = data[key]['sides']
        transferred = {k for k, v in sides.items() if v['datum']['floor_transferred']}
        assert transferred == ({'S', 'W'} if key == 'lev2' else set())
        assert not sides['N']['mirror']['pairs']
        symmetric = sides['S' if key == 'lev2' else 'E']
        assert len(symmetric['mirror']['pairs']) == len(symmetric['match']['pairs'])
        assert sides['W']['datum']['centre'] != sides['N']['datum']['centre']
