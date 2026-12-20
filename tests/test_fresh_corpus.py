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


def test_available_runs_subtract_only_door_intersection():
    from tools.hybrid.fresh.choose import available

    row = dict(length=10., edge=.1, peak=4.1, doors=[dict(offset=2.5, width=1.)])
    assert abs(available(row) - 4.5) < 1e-8
    assert available(dict(row, peak=.1)) == 0.
    assert available(dict(row, edge=2.1, peak=2.1)) == 9.


def test_axis_pairing_does_not_reuse_centres():
    from tools.hybrid.fresh.choose import mismatch

    assert mismatch([1., 2.], [1., 2.]) == 0.
    assert mismatch([1., 1.1], [1.]) == .5
    assert mismatch([1., 2.], []) == 0.
    assert mismatch([1., 2.], [3., 4.]) == 1.


def test_global_pair_choice_vs_brute_force():
    import itertools

    import numpy as np

    from tools.hybrid.fresh.choose import solve

    unary = np.array([[0, .7, .3], [0, .2, .5], [.3, .1, 0], [.2, 0, .4]])
    pair = np.array([[[0, .45, .2], [.4, .9, .3], [.2, .6, .2]],
                     [[.2, 1, .6], [.1, .35, 1], [.8, .2, .4]]])
    for axis, common in [(0, 0), (.3, 0), (.55, .4), (.5, .15)]:
        def cost(seq, a=axis, c=common):
            return sum(unary[i, j] for i, j in enumerate(seq)) + a * (
                pair[0, seq[0], seq[2]] + pair[1, seq[1], seq[3]]) + c * (
                len(seq) - max(seq.count(i) for i in seq))
        result = solve(unary, pair, (axis, common), [0, 1, 2])
        full = min(cost(seq) for seq in itertools.product(range(3), repeat=4))
        assert abs(cost(result) - full) < 1e-8


def test_room_projection_and_reversal():
    from tools.hybrid.fresh.rooms import spans

    room = dict(id=1, level=0, footprint=dict(type='Polygon', coordinates=[
        [[.3, .3], [3, .3], [3, 5.7], [.3, 5.7], [.3, .3]]]))
    row = dict(level=0, length=10., side='S')
    assert spans(row, [room], (10., 6.), .35) == [(0.3, 3., 1)]
    assert spans(dict(row, side='N'), [room], (10., 6.), .35) == [(7., 9.7, 1)]
    assert spans(dict(row, level=1), [room], (10., 6.), .35) == []
    assert spans(row, [room], (10., 6.), .25) == []


def test_room_split_and_adjacency():
    from tools.hybrid.fresh.rooms import adjacent, propose

    row = dict(level=0, length=8., side='S', edge=2.7, peak=2.7, doors=[])
    rooms = [(.3, 3.9, 1), (4.1, 7.7, 2)]
    boxes = propose(row, rooms, False)
    assert len(boxes) == 2
    assert adjacent(boxes[0], rooms) == [1]
    assert adjacent(dict(offset=4., width=1.2), rooms) == [1, 2]
    assert not adjacent(dict(offset=4., width=.1), rooms)


def test_saturation_not_rewarding_empty_wall():
    import numpy as np

    from tools.hybrid.fresh.robust import corrected, distance

    delta = np.array([[3., 1.5, 0.]])
    assert corrected(delta, np.array([[0, 1, 3]])).tolist() == [[3., 1., 0.]]
    assert distance([], [3.], True) == 1.
    assert distance([], [], True) == 0.
    assert distance([], [3.], False) == 0.


def test_consensus_equivalent_geometry():
    from tools.hybrid.fresh.robust import classes_for

    b = dict(offset=1., width=1., sill=.9, height=1.2)
    same = dict(offset=1. + 1e-14, width=1., sill=.9, height=1.2)
    assert classes_for([[b], [same], [], [], [dict(b, width=2.)]]) == [0, 0, 2, 2, 4]


def test_grouped_solver_all_orders_against_full_enumeration():
    import itertools

    import numpy as np

    from tools.hybrid.fresh.robust import solve_grouped

    unary = np.array([[0, .5, .5], [0, .1, .2], [.4, .4, 0], [.2, 0, .2]])
    labels = np.array([[0, 1, 1], [0, 1, 2], [0, 0, 2], [0, 1, 0]])
    pairs = np.array([[[0, 0, 1], [1, 1, 0], [1, 1, 0]],
                      [[.1, 0, .1], [.2, .15, .2], [0, .4, 0]]])

    def cost(seq):
        choice = [labels[i, j] for i, j in enumerate(seq)]
        common = min(sum(choice != labels[:, k]) for k in range(3))
        axis = pairs[0, seq[0], seq[2]] + pairs[1, seq[1], seq[3]]
        return sum(unary[i, j] for i, j in enumerate(seq)) + .3 * axis + .17 * common

    expected = min(cost(seq) for seq in itertools.product(range(3), repeat=4))
    for order in itertools.permutations(range(3)):
        result = solve_grouped(unary, (pairs, labels), (.3, .17), np.array(order))
        assert abs(cost(result) - expected) < 1e-8


def test_free_context_ignores_window_positions():
    from tools.hybrid.fresh.rooms import free_variants

    row = dict(edge=3., peak=3., length=10., doors=[])
    rooms = [[(.3, 5., 1), (6., 9.7, 2)]] * 8
    blind = [dict(row, windows=[])] * 8
    damaged = [dict(row, windows=[dict(offset=-2., width=1., sill=0.)])] * 8
    assert free_variants(blind, rooms) == free_variants(damaged, rooms)


def test_comparison_recovers_original_picks():
    from tools.hybrid.fresh.compare import selected

    pool = [dict(a=dict(boxes=[1]), b=dict(boxes=[2])), dict(a=dict(boxes=[3]), b=dict(boxes=[]))]
    assert selected(pool, [1, 0]) == [dict(boxes=[2]), dict(boxes=[3])]


def test_trim_balances_shared_gap_and_refuses_strict():
    from tools.hybrid.fresh.trim import profiles

    row = dict(edge=3., peak=3., length=6., doors=[])
    w = dict(offset=2., width=1., sill=.8, height=1.2)
    result = profiles(row, [w, dict(w, offset=3.8)], True)
    assert result['refused']
    assert result['wide'] == result['flat'] == 1
    assert result['bare'] == 0
    assert not profiles(row, [w], True)['refused']
    assert profiles(row, [], True)['refused'] is None


def test_trim_still_blocks_door_and_roof():
    from tools.hybrid.fresh.trim import profiles

    row = dict(length=10., edge=.5, peak=3.5, doors=[])
    w = dict(offset=3.5, width=1., sill=.9, height=1.2)
    assert profiles(row, [w], True)['flat'] == 1
    tight = dict(row, doors=[dict(offset=2.49, width=1.)])
    assert profiles(tight, [w], True)['bare'] == 1
    assert profiles(row, [dict(w, offset=3.18)], True)['bare'] == 1


def test_inapplicable_is_not_bare():
    from tools.hybrid.fresh.trim import profiles

    row = dict(edge=3., peak=3., length=6., doors=[])
    w = dict(offset=2., width=1., sill=.8, height=1., applicable=False)
    result = profiles(row, [w], True)
    assert result['bare'] == result['flat'] == result['wide'] == 0
    assert result['na'] == 1
    assert result['refused'] is None


def test_trim_display_preserves_sorted_intervals():
    from tools.hybrid.fresh.compare import trim_overlay

    row = dict(edge=3., peak=3., length=6., doors=[])
    w = dict(offset=2., width=1., sill=.8, height=1.2)
    overlay = trim_overlay(row, [dict(w, offset=3.8), w])
    assert sorted(v['profile'] for v in overlay) == ['flat', 'wide']
    assert [v['offset'] for v in overlay] == [2., 3.8]


def test_flat_request_is_not_wide_and_empty_not_success():
    from tools.hybrid.fresh.trim import profiles, restrict

    row = dict(edge=3., peak=3., length=6., doors=[])
    w = dict(offset=2., width=1., sill=.8, height=1.2)
    flat = profiles(row, [w], True, ('flat',))
    empty = profiles(row, [], True)
    assert flat['refused'] is False
    assert restrict([[flat, empty]], [0], False).tolist() == [[True, False]]
    assert restrict([[flat, empty]], [1], False).tolist() == [[True, True]]


def test_empty_cannot_rescue_strict_request():
    from tools.hybrid.fresh.trim import profiles, restrict

    row = dict(edge=3., peak=3., length=6., doors=[])
    w = dict(offset=2., width=1., sill=.02, height=1.2)
    impossible = profiles(row, [w], True)
    empty = profiles(row, [], True)
    assert restrict([[impossible, empty]], [0], False).tolist() == [[False, False]]


def test_raster_landmark_ambiguous_nearby_lines():
    import numpy as np
    import pytest

    from tools.hybrid.fresh.framing import locate

    im = np.full((90, 90), 255)
    im[:, 42:45] = 0
    assert locate(im, 43, 6, 0) == 43.5
    with pytest.raises(ValueError):
        locate(im, 75, 4, 0)
    im[:, 48] = 0
    with pytest.raises(ValueError):
        locate(im, 45, 6, 0)


def test_polygon_shell_accepts_two_tiers_and_rejects_crossing():
    import pytest

    from tools.hybrid.fresh.carpentry import pierce

    shape = [(0, 0), (12, 0), (12, 26), (0, 20)]
    holes = [[1, 1, 10, 5], [1, 8, 10, 11]]
    wall = pierce(shape, holes)
    assert len(wall.interiors) == 2
    assert wall.area == 12 * 23 - 9 * 7
    with pytest.raises(ValueError):
        pierce(shape, holes + [[2, 4, 11, 6]])
    with pytest.raises(ValueError):
        pierce(shape, [[1, 20, 10, 24]])


def test_plan_interval_outside_orientation():
    from tools.hybrid.fresh.framing import plan_interval

    assert plan_interval([10, 106], [16, 48], 96, False) == [6., 38.]
    assert plan_interval([10, 106], [16, 48], 96, True) == [58., 90.]


def test_loft_cut_does_not_invent_full_height_side():
    import shapely

    from tools.hybrid.fresh.carpentry import plan_cut

    wall = ('R', (96, 0), (0, 1), (0, 96))
    side = shapely.box(0, 0, 96, 86.5)
    assert plan_cut(side, wall, 2.6) == []
    assert len(plan_cut(side, wall, 1.35)) == 1


def test_stroke_measures_raster_uncertainty():
    import numpy as np

    from tools.hybrid.fresh.framing import stroke

    im = np.full((90, 90), 255)
    im[:, 42:45] = 0
    assert stroke(im, 43, 6, 0) == (42, 45)


def test_repeated_axes_are_not_unique_plan_gaps():
    from tools.hybrid.fresh.carpentry import cut_stats

    low = dict(kind='glass', sill=.8, height=1.2, frame_data=dict(plan=dict(id='R1')))
    upper = dict(low, sill=2.3)
    gable = dict(upper, frame_data=dict(plan=None))
    stats = cut_stats([low, upper, gable])
    assert stats == dict(gaps=1, linked=2, windows=3, lower=1, upper=2, missed_both=0)
    assert cut_stats([dict(low, height=.1)])['missed_both'] == 1


def test_plan_signatures_group_mirrors_and_stretches_but_respect_storeys():
    from tools.hybrid.fresh.inventory import signatures

    a = [(0, False, 0, 0, 2, 3), (0, True, 2, 0, 4, 2), (1, False, 0, 0, 2, 3)]
    rotated = [(i, o, 9 + y, 11 - b, 9 + z, 11 - x) for i, o, x, y, b, z in a]
    mirrored = [(i, o, -b, y, -x, z) for i, o, x, y, b, z in a]
    assert signatures(a) == signatures(rotated) == signatures(mirrored)
    stretch = [(i, o, x * 2, y, b * 2, z) for i, o, x, y, b, z in a]
    assert signatures(a)[0] != signatures(stretch)[0]
    assert signatures(a)[1] == signatures(stretch)[1]
    assert signatures(a)[1] != signatures(a[:2] + [(1, False, 2, 0, 4, 3)])[1]


def test_shell_normal_and_duplicate_perimeter():
    from tools.hybrid.fresh.envelope import boundary, face

    r = dict(id='r', outdoor=False, level=0, cell=dict(x=0, y=0, w=6, h=4))
    w = dict(x1=0, y1=.1, x2=6, y2=.1, rooms=['r'], thickness=.2, level=0, exterior=True)
    assert face(w, {'r': r})[1] == (0, -1)
    result = boundary([w, w], [r])
    assert result['duplicate_mm'] == 6000
    assert result['missing_mm'] == 14000
    assert result['extra_mm'] == 0


def test_solid_corner_separated_from_opening_and_height_contacts():
    from tools.hybrid.fresh.envelope import collisions

    front = dict(kind='outside', pos=[1, .1, 1], size=[2, .2, 2], wall='F')
    side = dict(front, pos=[.1, 1, 1], size=[.2, 2, 2], wall='L')
    pane = dict(kind='glass', pos=[.1, 1, 2.5], size=[.2, 1, 1], id='w', wall='L')
    assert collisions([front, side, pane])['corner_pairs'] == 1
    assert collisions([front, side, pane])['blocked'] == []
    assert collisions([front, dict(pane, pos=[.1, .5, 1])])['blocked'] == ['w']


def test_pane_intrusion_keeps_evidence_and_respects_touch():
    from tools.hybrid.fresh.envelope import collisions

    wall = dict(kind='outside', pos=[1, .15, 1.25], size=[2, .30, 2.5], wall='F')
    pane = dict(kind='glass', pos=[.15, .65, 1.45], size=[.3, .9, 1.4], id='w', wall='L')
    assert collisions([wall, pane])['intrusions'] == [
        dict(opening='w', host='L', obstacle='F', overlap_mm=[300, 100, 1400])]
    assert collisions([wall, dict(pane, pos=[.15, .75, 1.45])])['intrusions'] == []


def test_intrusion_width_in_local_axis_when_wall_is_thinner_than_overlap():
    from tools.hybrid.fresh.inventory import window_clashes

    d = dict(walls=[dict(id='n', x1=1., x2=2.), dict(id='w', x1=0., x2=0.)],
             openings=[dict(id='a', kind='window'), dict(id='b', kind='window'),
                       dict(id='c', kind='door')])
    events = [dict(opening=o, host=k, overlap_mm=[180, 90, 1000])
              for o, k in [('a', 'n'), ('b', 'w'), ('c', 'n')]]
    assert window_clashes(d, [dict(intrusions=events)]) == [180, 90]


def test_multiple_contacts_count_one_opening_by_host():
    from tools.hybrid.fresh.inventory import contact_counts

    walls = [dict(id='n', exterior=True), dict(id='w', exterior=False)]
    events = [dict(opening=o, host=k) for o, k in [('a', 'n'), ('a', 'n'), ('c', 'w')]]
    assert contact_counts(walls, [dict(intrusions=events)]) == dict(
        exterior=1, interior=1, events=3)


def test_dimension_chains_preserve_discrepancies_and_reversed_local_axis():
    import pytest

    from tools.hybrid.fresh.lev import chain

    record = chain([1750, 900, 1581, 900, 1870, 1500, 1500], 10000, True, True)
    assert record['error_mm'] == 1
    assert record['centres_mm'] == [7800, 5319, 2249]
    assert record['gaps_mm'] == [900, 900, 1500]
    assert chain([1800, 2700, 1500], 6000, False, False)['centres_mm'] == [1800, 4500]
    with pytest.raises(ValueError):
        chain([100, 200, 300, 400], 1000, True, False)
    with pytest.raises(ValueError):
        chain([100, 200, 300], 1000, True, False)


def test_schedule_distinguishes_transom_from_leaf_and_detects_conflicts():
    import pytest

    from tools.hybrid.fresh.lev import schedule

    words = [(10, 5, 'D01'), (10, 15, '920×2,040'), (10, 25, '960×2,600')]
    item = schedule(words, 8)['D01']
    assert item['unit'] == [960, 2600]
    assert item['leaf'] == [920, 2040]
    with pytest.raises(ValueError):
        schedule(words + [(10, 25, '900×2,500')], 8)
    with pytest.raises(ValueError):
        schedule(words[:2], 8)


def test_outline_alignment_rejects_moved_sill_despite_identical_heads():
    from tools.hybrid.fresh.lev import alignment

    frames = [(1, 10, 3, 35), (5, 10, 10, 35), (13, 10, 15, 35)]
    assert alignment(frames) == dict(top_spread_pt=0, bottom_spread_pt=0)
    assert alignment(frames + [(17, 10, 20, 33)])['bottom_spread_pt'] == 2


def test_schedule_outermost_ignores_nested_glass():
    from tools.hybrid.fresh.lev import outermost

    assert outermost([(0, 0, 2, 4), (0, 0, 1, 2), (3, 0, 5, 4)]) == [
        (0, 0, 2, 4), (3, 0, 5, 4)]


def test_cottage_uses_drawing_names_and_preserves_structural_door_gap():
    import pytest

    from tools.hybrid.fresh.hip import shell

    record = dict(side='E', centre=4920., gap=880, leaf=[820, 2040], unit=[860, 2500], sill=None)
    north = dict(side='N', centre=1500., gap=900, unit=[900, 2000], sill=500, leaf=None)
    items = {'D101': record, 'W103': north}
    house = shell(3, items)
    door, pane = sorted((b for b in house['boxes'] if 'id' in b), key=lambda b: b['id'])
    assert door['pos'] == pytest.approx([4.92, .045, 1.25])
    assert door['width'] == .88
    assert door['schedule']['unit'] == [860, 2500]
    assert pane['pos'] == pytest.approx([9.955, 1.5, 1.5])
    assert [w['id'] for w in house['walls']] == list('ENWS')
    with pytest.raises(ValueError):
        shell(3, dict(items, extra=dict(north, side='Z')))


def test_lev_modes_hide_opening_attributes_and_respect_glazing():
    from tools.hybrid.fresh.lev_cases import prepare

    def item(side, x):
        return dict(side=side, centre=x, gap=900, unit=[900, 2000], sill=500)

    obs = dict(openings={'D102': dict(item('W', 2200), sill=None), 'W101': item('E', 3100)})
    regular = prepare(3, obs, False)
    glass = prepare(3, obs, True)
    assert len(regular['truth']) == 1 and len(glass['truth']) == 2
    assert sum(len(row['doors']) for row in regular['blind']) == 1
    assert all(not row['doors'] and not row['windows'] for row in glass['blind'])
    obs['openings']['W101']['unit'][1] = 900
    assert prepare(3, obs, False)['given'] == regular['given']
    del obs['openings']['W101']
    assert prepare(3, obs, False)['blind'] == regular['blind']


def test_hints_remove_exactly_one_target_and_do_not_leak_other_heights():
    from tools.hybrid.fresh.anchors import trials

    gaps = [dict(offset=x, width=1.) for x in (2., 4.)]
    rows = [dict(level=0, side='W', windows=gaps, doors=[], length=6., edge=3., peak=3., pitch=3.)]
    truth = [dict(gap, level=0, side='W', id=i, sill=.6, height=2.) for i, gap in enumerate(gaps)]
    a, b = list(trials(rows, truth))
    assert a['rows'][0]['windows'] == gaps[1:]
    assert b['rows'][0]['windows'] == gaps[:1]
    truth[1]['height'] = 1.
    first, second = list(trials(rows, truth))
    assert first['pool'] == a['pool'] and second['pool'] != b['pool']
    assert first['scores']['copy']['mae_mm'] == 500
    assert a['scores']['copy']['mae_mm'] == 0


def test_anchor_may_cause_refusal_without_deleting_error():
    from tools.hybrid.fresh.anchors import anchored

    gap = dict(offset=1., width=1.)
    row = dict(windows=[gap], doors=[], edge=1., peak=1., length=4.)
    proposal = anchored(row, (.5, 2.), 0.)
    assert proposal['flags'] == ['roof']
    assert proposal['boxes'] == [] and proposal['raw'] == [dict(gap, sill=.5, height=2.)]


def test_best_rectangular_iou_bound_for_tall_openings():
    import pytest

    from tools.hybrid.fresh.anchors import max_iou

    p = dict(width=1.2, height=1.2)
    assert max_iou(p, dict(width=.9, height=2.1)) == pytest.approx(.48)
    assert max_iou(p, dict(width=.9, height=2.)) == pytest.approx(.50)


def test_hint_overlay_does_not_count_or_draw_hint_as_prediction():
    from tools.hybrid.fresh.anchors import trials
    from tools.hybrid.fresh.compare import demo_page

    gaps = [dict(offset=x, width=1.) for x in (2., 4.)]
    rows = [dict(level=0, side='W', windows=gaps, doors=[], length=6., edge=3., peak=3., pitch=3.)]
    truth = [dict(gap, level=0, side='W', id=i, sill=.6, height=2.) for i, gap in enumerate(gaps)]
    d = demo_page(next(trials(rows, truth)), truth)
    assert d['rows'][0]['hint'][0][0] == 1.5
    assert len(d['rows'][0]['truth']) == d['scores']['total'] == 1
    assert all(len(v['accepted']) == 1 for v in d['rows'][0]['variants'])


def test_anchor_requires_exact_axis_match_before_exclusion():
    import pytest

    from tools.hybrid.fresh.anchors import paired_targets

    gap = dict(offset=1., width=1.)
    row = dict(side='W', level=0, windows=[dict(gap, offset=4.), gap])
    targets = [dict(g, side='W', level=0, id=i) for i, g in enumerate(row['windows'])]
    with pytest.raises(ValueError):
        paired_targets([row], targets)


def test_hint_errors_keep_raw_refusals_and_report_empty_denominator():
    from tools.hybrid.fresh.transfer_audit import breakdown

    hint = dict(side='N', level=0)
    box = dict(offset=1., width=.9, sill=1., height=1.5)
    target = dict(box, side='W', level=1, sill=.6)
    pool = [dict(copy=dict(boxes=[], raw=[box], flags=['roof']))]
    result = breakdown(pool, [[target]], hint)
    assert result['copy']['other_side_other_level']['raw_mm'] == 400
    assert result['copy']['other_side_other_level']['kept_mm'] is None
    assert result['copy']['overall']['kept'] == 0


def test_shape_ceiling_ignores_position_and_reports_rectangles_only():
    from tools.hybrid.fresh.transfer_audit import format_ceiling

    pool = [dict(grid=dict(raw=[dict(width=1.2, height=1.2, offset=2.)]))]
    targets = [dict(id=i, width=.9, height=h, offset=8.) for i, h in enumerate([2., 2.1])]
    stats = format_ceiling(pool, targets)
    assert stats['possible50'] == 1 and stats['possible75'] == 0
    assert stats['limits'][1]['best'] == .48


def test_local_hint_is_limited_by_storey_side_or_width():
    from tools.hybrid.fresh.local_hint import propose

    row = dict(side='S', level=0, windows=[dict(offset=1., width=.9), dict(offset=3., width=1.5)],
               length=5., edge=3., peak=3., pitch=3., doors=[])
    hint = dict(side='N', level=0, width=1., sill=.4, height=2.2)
    result = propose(row, hint)
    assert [b['sill'] for b in result['similar']['raw']] == [.4, .9]
    assert result['row']['applied'] == 0
    assert result['floor']['applied'] == 2
    assert propose(dict(row, level=1), hint)['floor']['applied'] == 0
    assert propose(dict(row, level=1), hint)['copy']['applied'] == 2


def test_local_hint_query_has_no_vertical_input():
    from tools.hybrid.fresh.local_hint import query

    a, b = dict(width=1., offset=2.), dict(width=.9, offset=4.)
    rows = [dict(level=0, side='W', windows=[a]), dict(level=1, side='E', windows=[a, b])]
    assert query(rows) == (1, 0)
    assert query(rows[::-1]) == (0, 0)


def test_random_subset_exact_expected_loss():
    from tools.hybrid.fresh.local_hint import expected

    assert expected(1, 2, 50, 20) == 35
    assert expected(0, 2, 50, 20) == 50
    assert expected(2, 2, 50, 20) == 20


def test_query_ties_separate_similar_width_from_row_count():
    from tools.hybrid.fresh.local_hint import contenders

    row = dict(level=0, side='W', windows=[dict(width=w, offset=x)
                                          for x, w in enumerate([1., 1., 2.])])
    other = dict(row, side='S', windows=[dict(width=w, offset=x)
                                         for x, w in enumerate([1., 1.5, 2., 2.5])])
    assert contenders([row, other], True) == [(0, 0), (0, 1)]
    assert contenders([row, other], False) == [(1, i) for i in range(4)]


def test_twins_change_vertical_only_and_have_no_volume_conflicts():
    from tools.hybrid.fresh.twins import fixture, schemes, validate_shell

    rows = fixture(0)
    variants = schemes(rows)
    assert len(variants) == 8
    assert len({len(v) for v in variants.values()}) == 1
    assert all(v != variants['uniform'] for k, v in variants.items() if k != 'uniform')
    assert all(validate_shell(rows, v) for v in variants.values())


def test_fixed_plan_information_limit_after_one_hint():
    import numpy as np

    from tools.hybrid.fresh.identify import bound

    versions = np.array([[[0, 1000], [0, 1000], [0, 1000]],
                         [[0, 1000], [400, 1400], [0, 1000]]])
    assert bound(versions, [0]) == 100
    assert bound(versions, [1]) == 0


def test_identical_dimensions_do_not_force_matched_axis():
    from tools.hybrid.fresh.identify import f75

    assert f75([(.5, 2.), (.8, 2.)], [(.5, 2.), (.1, 1.)]) == .5


def test_paired_random_delta_uses_only_common_unevaluated_windows():
    import numpy as np

    from tools.hybrid.fresh.identify import paired_random

    mat = np.array([[999., 8., 1.], [1., 999., 7.], [10., 2., 999.]])
    assert np.allclose(paired_random(mat), [0., -1., 1.])


def test_decision_depth_on_three_unique_signals():
    import numpy as np
    import pytest

    from tools.hybrid.fresh.questions import resolve

    # Если первый ответ мал, спросить второе окно, иначе третье.
    versions = np.array([[[x, x + 1] for x in row] for row in
                         [(0, 0, 0), (0, 1, 0), (1, 0, 0), (1, 0, 1)]])
    result = resolve(versions)
    assert len(result['fixed']) == 3
    assert result['depth'] == 2
    with pytest.raises(ValueError):
        resolve(versions[[1, 2, 1]])


def test_random_control_reports_expectation_without_self_comparison():
    import numpy as np

    from tools.hybrid.fresh.identify import random_control

    arr = np.array([[0., 120.], [1., 0.]])
    assert random_control({'copy': arr}) == dict(mean_mm=60., mean_f75=.5)


def test_twin_metrics_equal_contour_matching_for_non_overlapping_gaps():
    from tools.hybrid.fresh.identify import f75
    from tools.hybrid.fresh.measure import evaluate

    a, b = [(.5, 2.), (.8, 2.)], [(.5, 2.), (.1, 1.)]

    def windows(values):
        return [dict(offset=i + 1., width=.8, sill=bottom, height=top-bottom)
                for i, (bottom, top) in enumerate(values)]

    n, tp = evaluate(windows(a), windows(b), 'mask75')
    assert f75(a, b) == tp / n


def test_replay_rejects_answer_outside_catalogue():
    import numpy as np
    import pytest

    from tools.hybrid.fresh.questions import replay, resolve

    versions = np.array([[[0., 2.]], [[1., 2.]]])
    with pytest.raises(ValueError, match='вне каталога'):
        replay(resolve(versions)['tree'], np.array([[.5, 2.]]))


def test_expansion_cannot_save_partial_row_by_deleting_conflicting_opening():
    from tools.hybrid.fresh.formats import expand
    row = dict(edge=3., peak=3., pitch=3., length=6., windows=[],
               doors=[dict(offset=.6, width=1.)])
    base = [dict(offset=x, width=1.2, height=1.2, sill=.9) for x in (1.8, 4.)]
    result = expand(row, {'base': dict(boxes=base)})
    assert result['flags']['door'] > 0
    assert all(len(item['boxes']) == 2 for item in result['variants'])
    assert all(item['boxes'][1]['offset'] in (3.7, 4., 4.3) for item in result['variants'])


def test_expansion_preserves_baseline_and_detects_overlap():
    from tools.hybrid.fresh.formats import expand, subset

    row = dict(edge=3., peak=3., pitch=3., length=6., windows=[], doors=[])
    base = [dict(offset=x, width=1.2, height=1.2, sill=.9) for x in (2., 4.)]
    result = expand(row, {'first': dict(boxes=base), 'same': dict(boxes=base)})
    assert result['flags']['overlap'] > 0
    assert [v['boxes'] for v in subset(result, '')] == [base]
    assert len(subset(result, 'XWZ')) == len(result['variants'])
    assert len(subset(result, 'XZ')) == 12


def test_equal_budget_keeps_empty_once_and_draws_without_replacement():
    from tools.hybrid.fresh.formats import budget

    row = [dict(id=j, boxes=[j]) for j in range(10)] + [dict(id=10, boxes=[])]
    sample = budget(row, 4, 783)
    assert sample == budget(row[::-1], 4, 783)
    assert len(sample) == 4 and len(set(sample)) == 4
    assert 10 in sample


def test_tied_ranges_match_enumeration_with_variable_window_counts():
    import itertools
    from statistics import mean

    import pytest

    from tools.hybrid.fresh.format_scores import statistics
    from tools.hybrid.fresh.measure import f1

    rows = [[(0, 0), (1, 0), (2, 1)], [(1, 1), (2, 2)]]
    scores = [f1(n + m, a + b, 3) for (n, a), (m, b) in itertools.product(*rows)]
    result = statistics(rows, [[0, 1, 2], [0, 1]], 3)
    assert result['mean'] == pytest.approx(mean(scores))
    assert result['lo'] == min(scores)
    assert result['hi'] == max(scores)
    assert result['ties'] == 6
    restricted = statistics(rows, [[1], [1]], 3)
    assert restricted['mean'] == restricted['lo'] == restricted['hi'] == f1(3, 2, 3)


def test_expand_guard_refuses_hidden_windows_and_changed_pool():
    import pytest

    from tools.hybrid.fresh.formats import propose
    from tools.hybrid.fresh.generate import free

    row = dict(edge=3., peak=3., pitch=3., length=6., windows=[], doors=[])
    pool = free(row)
    with pytest.raises(ValueError):
        propose(dict(row, windows=[dict(offset=1., width=1.)]), pool, 0)
    pool['grid']['boxes'].pop()
    with pytest.raises(ValueError):
        propose(row, pool, 0)


def test_format_view_remaps_sparse_paths_without_reordering_rows():
    from tools.hybrid.fresh.format_view import pack

    groups = [dict(variants=[dict(id=j, boxes=[dict(offset=x + j, width=.8, sill=.6, height=1.2)])
                             for j in range(5)]) for x in (10, 20)]
    stats = {'mask50': dict(factors={'X': dict(path=[3, 2],
                            linear=dict(worst=dict(path=[1, 2]), best=dict(path=[3, 4])))})}
    result = pack(groups, stats)
    value = result['scores']['mask50']['X']
    assert value['path'] == [1, 0]
    assert value['linear']['worst']['path'] == [0, 0]
    assert value['linear']['best']['path'] == [1, 1]
    assert result['rows'][0][1][0][0][0] == 12.6
    assert result['rows'][1][0][0][0][0] == 21.6


def test_row_distance_is_union_iou_not_best_window():
    import numpy as np
    import pytest
    import shapely

    from tools.hybrid.fresh.diversity import distances
    from tools.hybrid.fresh.measure import iou, shape

    a, b = [dict(offset=x, width=1., sill=.7, height=1.5) for x in (1., 3.)]
    c = dict(offset=1.7, width=2.2, sill=.6, height=1.1)
    groups = [[], [a], [b], [a, b], [c]]
    matrix = distances(groups)
    assert np.allclose(matrix, matrix.T)
    assert np.allclose(matrix.diagonal(), 0.)
    assert matrix[0, 3] == matrix[1, 2] == 1.
    assert matrix[1, 3] == pytest.approx(.5)
    joined = shapely.union_all([shape(w, 'mask') for w in [a, b]])
    assert matrix[3, 4] == pytest.approx(1. - iou(joined, shape(c, 'mask')))
    assert distances([[]]).tolist() == [[0.]]


def test_retention_rules_keep_empty_grid_budget_and_diversity():
    import numpy as np

    from tools.hybrid.fresh.diversity import reduce_row

    base = [0, 1, 2, 3]
    # Вариант 2 почти совпадает с сеткой 1. Вариант 4 наиболее удалён.
    x = np.array([0., .1, .11, .13, .8])
    d = abs(x[:, None] - x[None, :])
    direct = reduce_row(d, base, 1, False)
    hybrid = reduce_row(d, base, 2, False)
    assert direct == [0, 1, 4, 3]
    assert hybrid == [0, 1, 3, 4]
    assert reduce_row(np.zeros((1, 1)), [0], 0, False) == [0]
    assert reduce_row(np.ones((5, 5)), base, 1, True) == [0, 1, 4, 3]


def test_neutral_views_strip_author_and_use_exterior_axes():
    from tools.hybrid.fresh.screening import neutral

    house = dict(title='private title', family_id='secret', source='private',
                 roof=dict(width=10., depth=6., eave=3., ridge=5., type='hip'), levels=1,
                 walls=[dict(id=k, level=0) for k in 'ENWS'],
                 boxes=[dict(id='W1', kind='glass', wall='N', pos=[9.9, 4., 1.5],
                             size=[.1, 1., 2.], schedule=dict(centre=2000))])
    data = neutral(house)
    assert 'private' not in str(data) and 'secret' not in str(data) and 'W1' not in str(data)
    assert data['views'][1]['width'] == 6.
    assert data['views'][1]['openings'] == [[2., 1., .5, 2., False]]
    assert data['views'][0]['crown'] == [[0., 3.], [3., 5.], [7., 5.], [10., 3.]]


def test_screening_uses_visible_frame_and_does_not_hide_floor_dispute():
    from tools.hybrid.fresh.screening import opening

    block = dict(kind='door', size=[1., .25, 2.], pos=[3., 0., 3.9], level=1,
                 observation=dict(frame=[2.5, 3.5, -.074, 1.93]))
    assert opening(block, 2.9) == [3., 1., 2.826, 2.004, True]


def test_ifc_orthographic_views_are_exterior_and_share_scale():
    import numpy as np

    from tools.hybrid.fresh.od_views import cameras, projected

    p = np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.], [0., 0., 1.]])
    results = [projected(p, axis) for axis in cameras()]
    assert len(results) == 4
    for i, xyz in enumerate(results):
        assert np.allclose(xyz[:, 1], p[:, 2])
        assert np.allclose(xyz[:, 0], [p[:, 0], p[:, 1], -p[:, 0], -p[:, 1]][i])
        assert np.allclose(xyz[:, 2], [p[:, 1], -p[:, 0], -p[:, 1], p[:, 0]][i])


def test_ifc_inventory_tracks_missing_and_partial_geometry():
    from tools.hybrid.fresh.od_mesh import coverage

    counts = coverage({1: 'IfcWall', 2: 'IfcWall', 3: 'IfcWindow'}, [1, 3])
    assert counts['IfcWall'] == dict(total=2, drawn=1, missing=[2])
    assert counts['IfcWindow'] == dict(total=1, drawn=1, missing=[])


def test_ifc_views_depth_occludes_farther_facade(tmp_path):
    import numpy as np
    from PIL import Image

    from tools.hybrid.fresh.od_views import render

    planes = [[x, y, z] for y in [0., 1.] for x, z in [(0, 0), (1, 0), (1, 1), (0, 1)]]
    data = dict(points=np.array(planes), offsets=[0, 4, 8], kinds=['IfcWindow', 'IfcDoor'],
                faces=np.array([[0, 1, 2], [0, 2, 3], [4, 5, 6], [4, 6, 7]]))
    path = tmp_path / 'camera.png'
    assert render(data, path) == [1., 1., 1.]
    sheet = Image.open(path)
    near = sheet.getpixel((sheet.width // 4, sheet.height // 4))
    far = sheet.getpixel((sheet.width // 4, 3 * sheet.height // 4))
    assert near[2] > near[0]
    assert far[0] > far[2]


def test_ifc_focus_clips_distant_bodies_but_records_each_exclusion():
    import numpy as np

    from tools.hybrid.fresh.od_views import focus

    points = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 1]], dtype=float)
    data = dict(points=np.vstack([points, points + 300, points + 1]),
                offsets=[0, 3, 6, 9], ids=np.array([5, 6, 7]),
                kinds=np.array(['IfcWall', 'IfcBeam', 'IfcWindow']),
                faces=np.arange(9).reshape(3, 3))
    kept, omitted = focus(data, 2.)
    assert omitted == {'IfcBeam': [6]}
    assert kept['points'].shape == (6, 3)
    assert kept['faces'].tolist() == [[0, 1, 2], [3, 4, 5]]
    assert list(kept['ids']) == [5, 7]


def test_component_detection_separates_distant_ifc_sample_walls():
    import numpy as np

    from tools.hybrid.fresh.od_views import components

    low = np.array([[0, 0, 0], [1, 0, 0], [2, 0, 4], [100, 100, 0], [101, 100, 0]])
    high = low + 1
    assert components(low, high, .1) == [[0, 1, 2], [3, 4]]


def test_wall_orientation_ignores_short_edges_and_reversed_walls():
    import numpy as np

    from tools.hybrid.fresh.od_views import bearing

    edges = np.array([[0., 0.], [2., 2.], [2.1, 1.9], [.1, -.1]])
    assert abs(abs(bearing([edges, -edges])) - np.pi / 4) < 1e-8


def test_ifc_host_coordinates_rotate_about_scaled_origin():
    import numpy as np

    from tools.hybrid.fresh.od_links import local

    pose = np.array([[0, -1, 0, 10], [1, 0, 0, 20], [0, 0, 1, 0], [0, 0, 0, 1.]])
    points = np.array([[3., 6., 1.], [3.1, 8., 2.]])
    assert np.allclose(local(points, pose, .3), [[0., 0., 1.], [2., -.1, 2.]])
    assert pose[0, 3] == 10


def test_ifc_aggregate_coverage_distinguishes_unmeshed_container_and_missing_leaf():
    from tools.hybrid.fresh.od_links import leaves

    assert leaves(2, {2: [10, 11], 11: [13, 14]}) == {10, 13, 14}
    assert leaves(7, {}) == {7}


def test_space_slice_uses_actual_height_and_retains_hole():
    import numpy as np
    import pytest
    import shapely

    from tools.hybrid.fresh.od_rooms import section

    def sides(x, width, top):
        points = [[i, j, z] for z in [0., top] for i, j in
                  [(x, x), (x + width, x), (x + width, x + width), (x, x + width)]]
        return [[points[p] for p in tri] for i in range(4) for j in [(i+1) % 4]
                for tri in [(i, j, i+4), (i+4, j, j+4)]]

    faces = np.array(sides(0., 4., 5.) + sides(1., 1., 2.))
    low = section(faces, .55)
    assert low.area == pytest.approx(15.)
    assert not low.covers(shapely.Point(1.5, 1.5))
    assert section(faces, 3.5).area == pytest.approx(16.)
    assert section(faces, 5.5).is_empty


def test_ifc_contact_requires_stability_side_and_full_width():
    from tools.hybrid.fresh.od_rooms import classify

    full = {'-': {23: 1.}, '+': {}}
    expected = dict(status='stable', room=23, side='-')
    assert classify([full] * 9) == expected
    assert classify([full] * 8 + [{'-': {}, '+': {23: 1.}}])['status'] != 'stable'
    assert classify([full] * 8 + [{'-': {23: .94}, '+': {}}])['status'] != 'stable'
    assert classify([full] * 8 + [{'-': {23: .96, 24: .04}, '+': {}}])['status'] != 'stable'
    assert classify([{'-': {}, '+': {}}] * 9)['status'] == 'none'


def test_cut_spacing_uses_local_xz_and_host_even_for_stacked_glazing():
    from tools.hybrid.fresh.od_audit import packets

    def cut(key, host, x, z):
        return dict(id=key, host=host, bounds=[x, -.2, z, x+1, 0., z+1])

    cuts = [cut(5, 1, 1, 1), cut(3, 1, 1, 2.01), cut(4, 1, 2.02, 2.01),
            cut(1, 2, 1, 1), cut(2, 1, 1, 4)]
    assert packets(cuts, .025) == [[1], [2], [3, 4, 5]]
    assert len(packets(cuts, .001)) == 5


def test_cut_fill_comparison_uses_coordinates_not_size_or_depth():
    import pytest

    from tools.hybrid.fresh.od_audit import compare

    cut = [0., -.2, 1., 1., 0., 2.]
    fill = [.25, -.1, 1., 1.25, .1, 2.]
    assert compare(cut, fill) == dict(mm=[250., 0., 250., 0.], iou=.6)
    assert compare(cut, [2., -.2, 1., 3., 0., 2.])['iou'] == 0.
    with pytest.raises(ValueError):
        compare(cut, [0.] * 6)


def test_opening_difference_rejects_artificial_bridge_and_clips_to_wall():
    import shapely

    from tools.hybrid.fresh.od_voids import removed

    full = shapely.box(0, 0, 6, 3)
    cuts = {1: shapely.box(1, -.2, 2, 2), 2: shapely.box(1.9, 0, 3, 2),
            3: shapely.box(3.008, 1, 4, 2)}
    perforated = full - shapely.union_all(list(cuts.values()))
    result = removed(full, perforated, cuts)
    assert result['delta_mm2'] == 0
    assert result['outside_mm2'] == 200000
    assert sorted(c['cuts'] for c in result['components']) == [[1, 2], [3]]
    assert result['lost'] == []
    preserved = removed(full, full, cuts)
    assert preserved['lost'] == [1, 2, 3]
    assert preserved['delta_mm2'] == 4992000


def test_opening_difference_detects_one_cut_over_two_separate_voids():
    import shapely

    from tools.hybrid.fresh.od_voids import removed

    full = shapely.box(0, 0, 6, 3)
    unchanged = shapely.box(2, 1, 3, 2)
    cut = shapely.box(1, 1, 4, 2)
    result = removed(full, full - (cut - unchanged), {7: cut})
    assert result['split'] == [7]
    assert result['delta_mm2'] == 1000000
    assert all(c['cuts'] == [7] for c in result['components'])


def test_wall_cavity_contact_uses_true_span_at_each_z():
    import shapely

    from tools.hybrid.fresh.od_contact import sample

    region = shapely.Polygon([(0., 0.), (4., 0.), (4., 1.), (1., 1.), (1., 2.), (0., 2.)])
    room = {1: shapely.box(0., 0., 1., 2.)}
    assert sample(region, .25, 1., room) == {1: .25}
    assert sample(region, 1.5, 1., room) == {1: 1.}


def test_cavity_requires_same_cut_membership_and_room_at_all_depths():
    from tools.hybrid.fresh.od_contact import consistent

    good = dict(cuts=[11, 12], status='stable', room=1, side='-')
    assert consistent([good] * 3)
    assert not consistent([good] * 2)
    assert not consistent([good, good, dict(good, cuts=[11])])
    assert not consistent([good, good, dict(good, room=2)])
    assert not consistent([good, good, dict(good, side='+')])
    assert not consistent([dict(good, status='partial')] * 3)


def test_ray_through_seam_counts_each_surface_once_and_skips_recess():
    import numpy

    from tools.hybrid.fresh.od_rays import cross, through

    def slab(lo, hi):
        return [[[x, y, z] for x, z in face] for y in (lo, hi)
                for face in [[(0., 0.), (0., 2.), (2., 2.)], [(2., 2.), (2., 0.), (0., 0.)]]]

    points = numpy.array([[1., 1.], [1., .2], [3., 1.]])
    wall = numpy.array(slab(1., 1.25) + slab(1.35, 1.40))
    assert cross(wall, points) == [[1., 1.25, 1.35, 1.4], [1., 1.25, 1.35, 1.4], []]
    assert through(cross(wall, points), 1.32) == [False, False, False]
    assert through(cross(wall, points), 1.38) == [True, True, False]


def test_room_contacts_do_not_hide_windows_missing_central_depth():
    from tools.hybrid.fresh.od_contact import contact_stats

    row = dict(fraction=.25, cuts=[11], windows=[11], status='no_space_data')
    report = contact_stats([row, dict(row, fraction=.75)], {})
    assert report['missing_middle'] == [11]
    assert report['consistent_windows'] == 0


def test_ray_between_windows_inside_door_is_a_positive_void():
    from tools.hybrid.fresh.od_rays import probes

    parts = [dict(shape=f'POLYGON (({x} 0, {x+1} 0, {x+1} 2, {x} 2, {x} 0))', cuts=[x])
             for x in (0, 2, 4)]
    labels = {'0': 'IfcWindow', '2': 'IfcDoor', '4': 'IfcWindow'}
    rows = probes(dict(components=parts), labels)
    gaps = [r for r in rows if not r['cavity']]
    assert len(gaps) == 3
    assert all(r['expected'] and r['door'] for r in gaps)
    rows = probes(dict(components=[parts[0], parts[2]]), labels)
    assert all(r['expected'] == r['cavity'] for r in rows)


def test_unclipped_void_count_distinguishes_depth_profile_from_wall_edge():
    import shapely

    from tools.hybrid.fresh.od_voids import removed

    full = shapely.box(0, 0, 4, 3)
    notch = shapely.box(1, 0, 3, 5) - shapely.box(1.5, 0, 2.5, 4)
    result = removed(full, full - notch, {8: notch})
    assert result['unclipped_groups'] == [[8]]
    assert result['split'] == [8]


def test_section_diagram_preserves_holes_and_common_scale():
    import shapely

    from tools.hybrid.fresh.od_diagram import frame, outline
    from tools.hybrid.fresh.od_voids import removed

    full = shapely.box(0, 0, 4, 3)
    hole = shapely.box(1, 1, 3, 2)
    result = removed(full, full-hole, {1: hole})
    path = outline(shapely.from_wkt(result['material_wkt']))
    assert path.count('M') == path.count('Z') == 2
    low, y, width, height = frame([full, shapely.box(-2, -.5, 6, 3.5)])
    assert low < -2 and low + width > 6 and y < -3.5 and y + height > .5


def test_plan_ceiling_open_intervals_do_not_count_tangency_or_repeats():
    from tools.hybrid.fresh.od_plan import optimizer

    report = optimizer([(0., 1.), (1., 2.), (1.1, 2.), (-1., .2), (3., 4.)])
    assert report['one']['n'] == 2
    assert report['two']['n'] == 4
    assert report['all']['n'] == 4 and len(report['all']['cuts']) == 2
    assert report['unreachable'] == [4]


def test_plan_ceiling_matches_exhaustive_on_small_interval_families():
    from itertools import combinations

    from tools.hybrid.fresh.od_plan import optimizer

    choices = list(combinations([0., .2, .5, 1., 2., 3.], 2))
    probes = [.1, .3, .7, 1.5, 2.5]
    for subset in combinations(choices, 4):
        def best(n, subset=subset):
            return max(sum(any(a < h < b for h in hs) for a, b in subset)
                       for hs in combinations(probes, n))
        report = optimizer(subset)
        assert report['one']['n'] == best(1)
        assert report['two']['n'] == best(2)
        assert len(report['all']['cuts']) == next(n for n in range(1, 5) if best(n) == 4)


def test_horizontal_stacked_panes_can_have_same_x_and_a_real_lintel():
    from tools.hybrid.fresh.od_plan import folded

    def cavity(host, level, x, z0, z1):
        return dict(host=host, level=level, box=[x, z0, x+.8, z1])

    home = [cavity(7, 2, 1., .1, 1.8), cavity(7, 2, 1.0002, 2., 2.4),
            cavity(8, 2, 1., 2., 2.4), cavity(7, 3, 1., 2., 2.4)]
    assert folded(home, [0], [1, 2, 3]) == [[0, 1, 200.]]


def test_plan_levels_are_global_and_one_window_can_cross_two_drawings():
    from tools.hybrid.fresh.od_sheets import sheets

    rows = [dict(level=1, box=[0., .4, 1., 2.8]), dict(level=1, box=[0., 3., 1., 4.])]
    data = sheets(rows, {1: 0., 2: 1., 3: 2.}, [1.2])
    assert data == dict(n=2, omitted=0, repeated=1, own=1, foreign_only=1, raw=3)
    assert sheets(rows, {1: 0.}, [1.2])['omitted'] == 1


def test_best_height_pair_preserves_separate_xz_stories():
    from tools.hybrid.fresh.od_plan import analyze

    def pane(lower, upper):
        return dict(level=1, wall=1, host=22, level_z=0., wall_z=0., room_z=None,
                    box=[1., lower, 2., upper])

    summary = analyze([pane(.6, 1.4), pane(2.4, 2.8)])
    assert summary['added'] == 0
    assert summary['oracle_pairs'] == [[0, 1, 1000.]]


def test_anonymous_sections_same_for_tall_pane_and_stack_except_at_lintel():
    from tools.hybrid.fresh.od_strips import reconstruct, twins

    high, stack = twins([1.2, 2.2])
    assert high == stack
    assert len(reconstruct(high, True)) == 1
    high, stack = twins([1.2, 1.65, 2.2])
    assert high != stack
    assert len(reconstruct(high, True)) == 1
    assert len(reconstruct(stack, True)) == 2


def test_strip_recovery_does_not_merge_diagonal_touch_or_empty_layer():
    from tools.hybrid.fresh.od_strips import reconstruct

    data = dict(bounds=[0., 4.], layers=[[.5, [[0., 1.]]], [1.5, [[1., 2.]]],
                                        [2.5, []], [3.5, [[1., 2.]]]])
    assert len(reconstruct(data, True)) == 3
    data['layers'][1][1] = [[.9, 2.]]
    assert len(reconstruct(data, True)) == 2
    assert len(reconstruct(data, False)) == 3


def test_sections_score_splits_and_merges_on_observed_rows():
    import shapely

    from tools.hybrid.fresh.od_strip_scores import score
    from tools.hybrid.fresh.od_strips import twins

    tall = shapely.box(1., .3, 2., 2.7)
    separated = [shapely.box(1., .3, 2., 1.5), shapely.box(1., 1.8, 2., 2.7)]
    data, _ = twins([1.2, 2.2])
    assert score(data, separated, True)['merge'] == 1
    assert score(data, [tall], False)['split'] == 1
    assert score(data, [tall], True)['split'] == 0


def test_scan_index_checks_identity_and_extra_metadata_rejected(tmp_path):
    import pytest

    from tools.hybrid.fresh.od_scan import store
    from tools.hybrid.fresh.od_strip_scores import checked
    from tools.hybrid.fresh.od_strips import reconstruct, twins

    wall = twins([1.2])[0]
    with pytest.raises(ValueError):
        reconstruct(dict(wall, level=5), True)
    p = tmp_path / 'case'
    data = dict(test=dict(n=1, walls=[wall]))
    store(p, data, dict(walls=[1], source='example'))
    assert checked(p, 'example')[0] == data
    p.with_suffix('.scan.json').write_text('{}')
    with pytest.raises(ValueError):
        checked(p, 'example')


def test_many_to_one_error_counts_targets_lost():
    import shapely

    from tools.hybrid.fresh.od_strip_scores import score

    stack = [shapely.box(1., z, 2., z + .8) for z in range(5)]
    data = dict(bounds=[0., 5.], layers=[[z+.4, [[1., 2.]]] for z in range(5)])
    stats = score(data, stack, True)
    assert stats['merge'] == 1 and stats['merge_excess'] == 4
    stats = score(data, [shapely.box(1., 0., 2., 5.)], False)
    assert stats['split'] == 1 and stats['split_excess'] == 4


def test_mesh_vertex_layers_capture_six_mm_lintel_and_repeat_height():
    import numpy

    from tools.hybrid.fresh.od_events import event_edges, exact

    vertices = numpy.zeros((2, 3, 3))
    vertices[:, :, 2] = [[0., 1., 1.00635], [1.00000004, 1.00635, 3.]]
    edges = event_edges([vertices, vertices.copy()])
    assert edges == [0., 1., 1.00635, 3.]
    layers = [[.5, [[0., 1.]]], [1.003175, []], [2., [[0., 1.]]]]
    parts = exact(layers, edges)
    assert len(parts) == 2
    assert round(parts[0].distance(parts[1]), 6) == .00635


def test_mesh_events_do_not_recover_triangle_from_one_mid_width():
    import shapely

    from tools.hybrid.fresh.measure import iou
    from tools.hybrid.fresh.od_events import exact

    triangle = shapely.Polygon([(0., 0.), (2., 0.), (1., 2.)])
    part, = exact([[1., [[.5, 1.5]]]], [0., 2.])
    assert iou(triangle, part) == .6


def test_sweep_two_probes_recover_a_sloping_edge_and_flat_edge():
    import shapely

    from tools.hybrid.fresh.od_sweep import slab

    layers = [[.5, [[.25, 1.75], [3., 4.]]], [1.5, [[.75, 1.25], [3., 4.]]]]
    parts, reason = slab((0., 2.), layers)
    assert not reason
    assert parts[0].equals(shapely.Polygon([(0., 0.), (2., 0.), (1., 2.)]))
    assert parts[1].equals(shapely.box(3., 0., 4., 2.))


def test_sweep_falls_back_when_number_width_or_order_is_inconsistent():
    from tools.hybrid.fresh.od_sweep import slab

    def reason(left, right):
        return slab((0., 2.), [[.5, left], [1.5, right]])[1]
    assert reason([[1., 2.]], []) == 'count'
    assert reason([[1., 3.]], [[1., 1.1]]) == 'width'
    assert reason([[0., 1.], [1.1, 2.]], [[0., .7], [1.45, 2.]]) == 'overlap'


def test_sweep_cannot_observe_a_short_void_between_two_probes():
    from tools.hybrid.fresh.od_sweep import slab

    assert slab((0., 2.), [[.5, []], [1.5, []]]) == ([], None)


def test_sweep_oblique_cut_can_be_invisible_between_two_vertex_probes():
    import numpy
    import shapely

    from tools.hybrid.fresh.od_scan import slice_at
    from tools.hybrid.fresh.od_sweep import crossing_edges, scan

    def sides(lo, hi, depth, slope):
        vertices = [[x, y + slope*(z-1.), z] for z in (0., 2.) for x, y in
                    ((lo, -depth), (hi, -depth), (hi, depth), (lo, depth))]
        keys = [face for i in range(4) for j in [(i+1) % 4]
                for face in [[i, j, j+4], [i, j+4, i+4]]]
        return numpy.asarray(vertices)[keys]

    full = sides(0., 3., 1.2, 0.)
    cut = sides(1., 2., .1, 1.)
    pair = full, numpy.vstack([full, cut])
    body = pair, 0., 0., 2., 0.
    assert slice_at(pair, 0., 1.) == [[1., 2.]]
    assert scan(body)[3]['linear'] == []
    assert {.9, 1.1} <= set(crossing_edges(pair, 0.))
    resolved = scan(body, crossings=True)[3]['linear']
    assert shapely.union_all(resolved).equals(shapely.box(1., .9, 2., 1.1))


def test_site_road_projection_has_no_opening_input_and_is_invariant_to_pose():
    import numpy as np
    import pytest

    from tools.hybrid.fresh.skr_site import street

    corners = np.array([[12.8, 0.], [0., 0.], [12.8, 9.4], [0., 9.4]])
    line = np.array([[-10., -15.], [-10., 20.]])
    transform = np.array([[0., 1.], [-1., 0.]])
    for m in (np.eye(2), transform):
        result = street(corners @ m + 10., line @ m + 10., 1.)
        assert result['nearest'] == 'W'
        assert result['distance']['W'] == pytest.approx(10.)
        assert result['distance']['N'] == pytest.approx(16.4)


def test_veranda_opens_only_on_three_new_walls_and_reverses_north_and_east():
    import pytest

    from tools.hybrid.fresh.skr_site import exterior

    expected = {'VN': (.5, 2.), 'VE': (.8, 3.62), 'VS': (.65, 2.)}
    edges = {'VN': [2., 3.5], 'VE': [2., 4.82], 'VS': [.65, 2.]}
    for side, pair in exterior(edges).items():
        assert pair == pytest.approx(expected[side])
    with pytest.raises(ValueError):
        exterior(dict(edges, VE=[2.]))


def test_veranda_geometry_has_three_walls_and_open_join_with_main_volume():
    import pytest

    from tools.hybrid.fresh.skr_wing import apron

    walls = {w['id']: w for w in apron()}
    assert set(walls) == {'VE', 'VN', 'VS'}
    assert walls['VN']['x2'] == walls['VS']['x1'] == 12.8
    assert walls['VE']['x1'] + .155 == pytest.approx(16.8)
    assert walls['VE']['y1'] == pytest.approx(3.48 + .31)
    assert walls['VE']['y2'] == pytest.approx(9.10 - .31)


def test_veranda_visibility_splits_ground_and_upper_windows_at_same_axis():
    from tools.hybrid.fresh.skr_wing import obstruction

    inside = dict(gap=[4.24, 5.15], level=0, sill=0., height=2.1, wall='E')
    assert obstruction(inside)['wall'] == 1.
    upper = obstruction(dict(inside, level=1))
    assert upper['wall'] == 0. and .5 < upper['railing'] < .52
    assert obstruction(dict(inside, gap=[1., 2.]))['wall'] == 0.
    assert obstruction(dict(inside, wall='W'))['wall'] == 0.


def test_skr_new_terrace_label_does_not_replace_an_old_window_by_assumption():
    from tools.hybrid.fresh import skr
    from tools.hybrid.fresh.skr_wing import compare_east

    assert skr.TYPES[skr.LABELS['E'][1][1]] == 'glazed_door'
    old = dict(wall='E', level=1, gap=[4., 5.], sill=1.5, height=.6, kind='window')
    door = dict(old, kind='glazed_door', sill=0., height=2.1)
    result = compare_east({'E2.2': old}, {'E2.2': door})['E2.2']
    assert result['before']['railing'] == 0.
    assert result['after']['railing'] > .50
    assert result['raised']['railing'] > result['after']['railing']
    assert result['kind'] == ['window', 'glazed_door']


def test_pairs_hide_free_axes_and_keep_given_axes_and_area():
    from tools.hybrid.fresh.alternatives import collection, plan, verify

    cases = collection()
    assert len(cases) == len({tuple(c['size']) for c in cases}) == 8
    for i, case in enumerate(cases):
        assert verify(case)['n'] > 0
        assert plan(case, 0) == plan(case, 1)
        assert any(p[2] == 'window' for r in plan(case, 0) for p in r) == (i >= 4)
        assert case['variants'][0] != case['variants'][1]


def test_pairs_reject_moved_door_changing_window_size_or_plan_and_cropped_accent():
    from copy import deepcopy

    import pytest

    from tools.hybrid.fresh.alternatives import collection, verify

    cases = collection()
    for i, kind, field in [(0, 'door', 0), (0, 'window', 1), (0, 'window', 2),
                           (4, 'window', 0), (4, 'zone', 1), (4, 'zone', 0)]:
        case = deepcopy(cases[i])
        alt = case['variants'][1]
        cut = alt['zone'] if kind == 'zone' else next(
            c for row in alt['rows'] for c in row if c[-1] == kind)
        cut[field] += 2000 if kind == 'zone' and field == 0 else 1
        with pytest.raises(ValueError):
            verify(case)


def test_unmarked_entrance_trial_removes_all_hidden_accents_and_plans():
    import json

    from tools.hybrid.fresh.alternatives import collection, entrance

    c = collection()[4]
    neutral = entrance(c, False)
    assert 'entry' not in neutral and 'plan' not in neutral and 'variants' not in neutral
    assert 'zone' not in json.dumps(neutral)
    assert neutral == entrance(dict(c, entry=-1), False)
    assert entrance(c, True)['zone'] == [c['entry'], 1800, 2700]


def test_house_recipes_require_complete_paths_and_keep_passive_empty_walls():
    from tools.hybrid.fresh.shortlist import paths

    def group(empty=False, wide=True):
        origins = [dict(source='grid', dx=0., z=None, width=None)]
        box = dict(offset=1., width=1., height=1., sill=.8)
        variants = [dict(id=0, boxes=[] if empty else [box], origins=origins)]
        if wide and not empty:
            variants.append(dict(id=1, boxes=[dict(box, offset=2.)],
                                 origins=[dict(origins[0], width=1.8)]))
        return dict(variants=variants)

    assert paths([group(), group(True)], ['grid'])['houses'] == [[0, 0], [1, 0]]
    assert paths([group(), group(wide=False)], ['grid'])['houses'] == [[0, 0]]
    assert paths([group(True), group(True)], ['grid'])['houses'] == []


def test_house_distances_are_area_weighted_including_empty_rows():
    import pytest

    from tools.hybrid.fresh.shortlist import matrix

    large = dict(offset=3., width=3., sill=0., height=1.)
    small = dict(large, width=1.)
    variants = [[[large]], [[small], []], [[], [large]]]
    d = matrix(variants, [[0, 0, 0], [0, 1, 0], [0, 0, 1]])
    assert d[0, 1] == pytest.approx(.25)
    assert d[1, 2] == pytest.approx(4/7)
    assert d[0, 0] == 0.


def test_shortlists_greedy_average_improves_coverage_and_ties_are_explicit():
    import numpy as np

    from tools.hybrid.fresh.shortlist import select

    x = np.array([0., .1, .2, .8, .9])
    m = np.abs(x[:, None] - x[None, :])
    results = select(m, False)
    assert results['cover'][:2] == [2, 3]
    assert results['far'][:2] == [2, 4]
    assert results['center'][:2] == [2, 1]
    assert select(m, True)['cover'][1] == 4
    for ids in results.values():
        assert sorted(ids) == list(range(5))


def test_expected_best_shortlist_matches_exhaustive_subsets_including_ties():
    from itertools import combinations
    from statistics import mean

    import pytest

    from tools.hybrid.fresh.shortlist_scores import expected

    values = [.1, .1, .3, .7, .8, .8]
    for b in range(1, 8):
        actual = mean(max(x) for x in combinations(values, min(b, len(values))))
        assert expected(values, b) == pytest.approx(actual)
    with pytest.raises(ValueError):
        expected([], 1)


def test_one_complete_project_is_not_a_row_oracle():
    from tools.hybrid.fresh.shortlist_scores import ceilings

    rows = [[(1, 1), (2, 0), (0, 0)], [(1, 0), (1, 1), (2, 2)]]
    scores = ceilings(rows, [[0, 0], [1, 1]], 3)
    assert scores['full'] == .4
    assert scores['same_rows'] == .8
    assert scores['all_rows'] == 1.


def test_design_classes_are_independent_of_order_with_inclusive_boundaries():
    from tools.hybrid.fresh.shortlist_classes import buckets

    sample = [[.35, .8, 1.], [.6, 1.25, 1.5], [.61, .79, .9], [.34, 1.26, 1.6]]
    rows = buckets(sample)
    assert rows['width'] == [[2], [0, 1], [3]]
    assert rows['height'] == [[3], [0, 1], [2]]
    assert rows['shape'] == [[2], [0, 1], [3]]


def test_strata_cover_integrates_tied_choices_and_empty_strata():
    from itertools import product
    from statistics import mean

    import pytest

    from tools.hybrid.fresh.strata_scores import distribution

    values = [.1, .2, .2, .7, .8, .9]
    for groups in [[[1, 2, 4], [3], [0, 5]], [[0, 2], [], [4, 5]], [[0], [1], [2]]]:
        best = [max(values[i] for i in ids) for ids in product(*filter(bool, groups))]
        report = distribution(values, groups)
        assert report['lo'] == min(best)
        assert report['hi'] == max(best)
        assert report['expected'] == pytest.approx(mean(best))
        assert report['ties'] == len(best)


def test_shortlist_page_keeps_same_project_on_all_four_sides():
    import pytest

    from tools.hybrid.fresh.shortlist_view import card

    b = dict(offset=1., width=1., sill=.7, height=1.5)
    groups = [dict(variants=[dict(boxes=[]),dict(boxes=[b])]) for _ in range(4)]
    results = dict(mask50=dict(details=[dict(n=2,tp=1,f1=.5)]))
    obj = card(0, [0,1,1,0], groups, results)
    assert list(map(len,obj['sides'])) == [0,1,1,0]
    assert obj['size'] == [1.,1.5]
    with pytest.raises(ValueError):
        card(0, [0,0,1,0], groups, results)
