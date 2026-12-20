"""Проверки нового корпуса без чтения прежней разметки."""
from tools.hybrid.fresh.extract import external_status, storey_status


def test_independent_external_flags():
    assert external_status(True, None) == 'opening_only'
    assert external_status(None, None) == 'unknown'
    assert external_status(False, True) == 'conflict'
    assert external_status(True, True) == 'both_external'
    assert external_status(False, False) == 'both_internal'


def test_storey_conflict():
    levels = {41: 0, 45: 3000, 50: 6000}
    assert storey_status(41, [0, 0, 3710, 500, 60, 4490], levels) == 'conflict'
    assert storey_status(45, [0, 0, 3710, 500, 60, 4490], levels) == 'within'
    assert storey_status(50, [0, 0, 6450, 500, 60, 7100], levels) == 'no_upper_bound'
    assert storey_status(None, [], levels) == 'unknown'


def test_component_geometry():
    from tools.hybrid.fresh.extract import envelope

    assert envelope([[1, 0, 0, 2, 1, 1], [0, -1, 3, 5, 5, 4]]) == [0, -1, 0, 5, 5, 4]
    assert envelope([]) == []


def test_roof_is_not_next_floor():
    levels = {36: 0, 40: 2900, 45: 5800, 50: 6800}
    assert storey_status(45, [0, 0, 6910, 1, 1, 8090], levels, {50}) == 'roof_zone'
    assert storey_status(36, [0, 0, 3210, 1, 1, 4150], levels, {50}) == 'conflict'


def test_catalogue_keeps_duplicate_versions():
    from tools.hybrid.fresh.catalogue import catalogue

    row = ('<tr><td>HOUSE</td><td><a href="http://www.ag.ndsu.edu/aben-plans/7127.pdf">'
           '<u>7127</u></a></td><td>54</td><td>7</td></tr>')
    source = row + row.replace('54', '86R') + row.replace('7127', '7000')
    records = list(catalogue(source))
    assert len(records) == 2
    assert records[0]['family'] == records[1]['family'] == '7127'
    assert records[0]['url'] == records[1]['url']


def test_dxf_match():
    from tools.hybrid.fresh.concepts import segment

    w = dict(x1=0, y1=0.15, x2=2.5, y2=0.15)
    o = dict(offset=1.25, width=0.6)
    assert segment(w, o) == (0.95, 0.15, 1.55, 0.15)
    v = dict(x1=0.15, y1=2.5, x2=0.15, y2=0)
    assert segment(v, o) == (0.15, 0.95, 0.15, 1.55)


def test_solid_wall_with_window():
    from tools.hybrid.fresh.volume import solid

    opening = dict(offset=1.5, width=1., sill=0.8, height=1.4)
    parts = solid(4., 3., [opening])
    assert abs(sum((b - a) * (d - c) for a, b, c, d in parts) - 10.6) < 1e-8
    for a, b, c, d in parts:
        assert b <= 1 or a >= 2 or d <= 0.8 or c >= 2.2


def test_reject_overlapping_cuts():
    import pytest

    from tools.hybrid.fresh.volume import solid

    opening = dict(offset=1.5, width=1., sill=0.8, height=1.4)
    with pytest.raises(ValueError, match='Проём'):
        solid(4., 3., [opening, opening])


def test_glazing_bijection():
    from tools.hybrid.fresh.concepts import bijection, traces

    wall = dict(x1=0, y1=0, x2=4, y2=0, thickness=.25)
    opening = dict(offset=1.5, width=1.)
    lines = list(traces(wall, opening))
    assert lines == [(1., -.125, 2., -.125), (1., 0, 2., 0), (1., .125, 2., .125)]
    assert bijection(lines, lines[::-1])['verified']
    assert bijection(lines, lines[:2])['missing'] == 1
    assert bijection(lines, lines + [lines[0]])['ambiguous'] == 1
    assert bijection(lines + [lines[0]], lines)['reused'] == 1
    assert bijection(lines[:1], lines)['extra'] == 2


def test_party_wall_not_detached():
    from tools.hybrid.fresh.concepts import stratum

    home = dict(program=dict(title='house', summary='', building_type='residential'),
                walls=[dict(party=False)], rooms=[dict(type='kitchen')])
    assert stratum('house', home) == 'candidate'
    assert stratum('house-duplex', home) != 'candidate'
    home['walls'][0]['party'] = True
    assert stratum('house', home) != 'candidate'


def test_skr_plan_orientation_and_odd_edges():
    import pytest

    from tools.hybrid.fresh.skr import gaps

    assert gaps([1, 2, 5, 6], 10, True) == [(4, 5), (8, 9)]
    assert gaps([5, 2, 1, 6], 10, False) == [(1, 2), (5, 6)]
    with pytest.raises(ValueError):
        gaps([1, 2, 3], 10, False)


def test_skr_nested_frames_are_one_opening():
    from tools.hybrid.fresh.skr import outer_frames

    full = (5, 10, 25, 30)
    assert outer_frames([(5, 10, 15, 30), full, (15, 10, 25, 30), full]) == [full]


def test_skr_report_unclipped_dimensions():
    from tools.hybrid.fresh.skr import compare

    result = compare((1., 2.), (1.1, 2., -.08, 2.1))
    assert set(result['flags']) == {'axis', 'width', 'floor'}
    assert result['frame'][2] == -.08
    assert result['sill'] == 0.
    assert result['width'] == 1.
    assert result['height'] == 2.1


def test_skr_section_requires_intersection():
    import pytest

    from tools.hybrid.fresh.skr import cross_check

    cut = dict(wall='N', level=1, gap=[2, 4], frame=[2.02, 3.98, 1.53, 2.09], flags=[])
    cross_check([cut], ('N', 1), 9.9, (1.2, 2.12))
    assert cut['flags'] == ['section']
    assert cut['section_mm'] == [330., -30.]
    with pytest.raises(ValueError):
        cross_check([cut], ('N', 1), 3., (1.2, 2.12))


def test_skr_corner_solids_and_normals():
    from tools.hybrid.fresh.rebuild import walls

    ws = list(walls(0))
    assert [w['normal'] for w in ws] == [[0, -1], [1, 0], [0, 1], [-1, 0]]
    assert ws[1]['y1'] == ws[0]['thickness']
    assert ws[2]['x1'] == ws[0]['x2']


def test_floor_triangles_exclude_ceiling_and_void():
    from tools.hybrid.fresh.kit import footprint

    points = [[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 1], [1, 0, 1], [0, 1, 1]]
    assert footprint(points, [0, 1, 2, 0, 2, 3, 3, 4, 5]).area == .5


def test_room_contacts_both_sides_and_partial():
    import shapely

    from tools.hybrid.fresh.kit import contacts

    spaces = {1: shapely.box(0, .3, 2, 2), 2: shapely.box(1, -2, 2, 0)}
    span = (.5, 1.5)
    assert contacts((0, .3), span, 0, spaces) == {1: 1.0, 2: .5}
    assert contacts((0, .3), span, 1, spaces) == {1: 1.0}
    assert contacts((3, 3.3), span, 0, spaces) == {}


def test_kit_input_excludes_openings():
    from tools.hybrid.fresh.kit import plan_input

    walls = [dict(id=100, side='W', level=0, thickness=.3, length=5.)]
    doors = [dict(id=20, kind='door', wall=100, width=.9, offset=3., height=2., sill=0)]
    windows = [dict(id=21, kind='glass', wall=100, width=.8, offset=1., height=1.2, sill=.6)]
    assert plan_input(walls, doors, False) == plan_input(walls, doors + windows, False)
    given = plan_input(walls, doors + windows, True)
    assert given[0]['windows'] == [dict(width=.8, offset=1.)]
    assert given[0]['doors'] == [dict(width=.9, offset=3.)]


def test_kit_profile_rejects_bounding_square():
    from tools.hybrid.fresh.kit import profile

    cut = dict(points=[[0, 0, 1], [.5, 0, .5], [1, 0, 1], [.5, 0, 1.5]],
               faces=[0, 1, 2, 0, 2, 3])
    p = profile(cut, 0)
    assert p['area_m2'] == .5
    assert not p['rectangular']


def test_kit_slice_open_wall_and_cut():
    import shapely

    from tools.hybrid.fresh.kit import slice_wall

    points = [[0, 0, z] for z in [0, 2]] + [[1, 0, z] for z in [0, 2]]
    points += [[1, .3, z] for z in [0, 2]] + [[0, .3, z] for z in [0, 2]]
    faces = []
    for a in range(0, 8, 2):
        b = (a + 2) % 8
        faces.extend([a, b, b + 1, a, b + 1, a + 1])
    sections = slice_wall(dict(points=points, faces=faces), 1.2)
    assert len(sections) == 1
    assert abs(shapely.Polygon(sections[0]).area - .3) < 1e-8


def test_new_inputs_hide_window_targets():
    from tools.hybrid.fresh.cases import inputs

    rows = [dict(side='W', level=1, length=10., edge=.5, peak=3.38, pitch=2.7)]
    opening = dict(kind='window', side='W', level=1, offset=5., width=1., sill=.8, height=1.)
    assert inputs(rows, [opening], False) == inputs(rows, [], False)
    given = inputs(rows, [opening], True)
    assert given == inputs(rows, [dict(opening, height=9., sill=-99.)], True)
    assert given[0]['windows'] == [dict(offset=5., width=1.)]


def test_both_jambs_must_fit_gable():
    from tools.hybrid.fresh.generate import violations

    row = dict(length=10., edge=.5, peak=3.38, doors=[])
    clear = dict(offset=5., width=1., height=1.2, sill=.9)
    assert not violations(row, clear)
    assert 'roof' in violations(row, dict(clear, offset=3.))
    assert 'roof' in violations(row, dict(clear, offset=7.))
    assert 'roof' in violations(dict(row, peak=.5), clear)
    assert 'door' in violations(dict(row, doors=[dict(offset=5., width=1.)]), clear)


def test_matching_and_oracle():
    from tools.hybrid.fresh.measure import best_pool, matches

    assert matches([[0, 1], [0]], 2) == 2
    assert matches([[0], [0], [0]], 1) == 1
    assert matches([], 2) == 0
    assert best_pool([[(2, 1), (0, 0)], [(4, 1), (1, 1)]], 2)['tp'] == 2
    assert best_pool([[(9, 1), (0, 0)], [(1, 1)]], 2)['n'] == 1


def test_oracle_agrees_with_exhaustive_search():
    import itertools

    import numpy as np

    from tools.hybrid.fresh.measure import best_pool, f1

    rng = np.random.default_rng(783)
    for count in range(1, 5):
        rows = []
        for _ in range(count):
            variants = []
            for _ in range(4):
                n = int(rng.integers(6))
                variants.append((n, int(rng.integers(0, min(2, n) + 1))))
            rows.append(variants)
        full = max(f1(sum(n for n, _ in v), sum(tp for _, tp in v), 2 * count)
                   for v in itertools.product(*rows))
        assert best_pool(rows, 2 * count)['f1'] == full


def test_incompatible_roof_means_empty_row_not_partial_given():
    from tools.hybrid.fresh.generate import free, given

    row = dict(edge=.5, peak=.5, length=12., doors=[], pitch=2.7,
               windows=[dict(offset=6., width=1.)])
    assert all(not v['boxes'] for v in free(dict(row, windows=[])).values())
    assert all(v['flags'] == ['roof'] and len(v['raw']) == 1 and not v['boxes']
               for v in given(row).values())


def test_horizontal_truth_modes_and_contour():
    from tools.hybrid.fresh.measure import evaluate

    box = dict(offset=1., width=2., sill=0., height=2.)
    diamond = dict(box, contour=[[0., 1.], [1., 0.], [2., 1.], [1., 2.]])
    assert evaluate([box], [diamond], 'bbox75') == (1, 1)
    assert evaluate([box], [diamond], 'mask75') == (1, 0)
    assert evaluate([box, box], [diamond], 'mask50') == (2, 1)


def test_comparison_contour_uses_observations():
    from tools.hybrid.fresh.compare import polygon

    box = dict(offset=1., width=1., height=1.5, sill=.5)
    assert polygon(box) == [[.5, .5], [1.5, .5], [1.5, 2.], [.5, 2.]]
    contour = [[0, 0], [1, 0], [1, 1]]
    assert polygon(dict(box, contour=contour)) == contour
