"""F20. Контроль исходной роли, пропусков размеров и подмен."""
import json

import pytest

from tools.hybrid.fresh import passport


def test_unmarked_threshold_is_not_a_measured_zero():
    row = dict(side='W', centre=1200, gap=1500, unit=[1480, 2500], sill=None,
               leaf=[1440, 2040], page=9, at_pt=[30, 40], gap_delta=20)
    block = passport.scheduled('D102', row)
    assert block['kind'] == 'glazed_door'
    assert block['width'] == 1500 and block['unit'] == [1480, 2500]
    assert block['sill'] is None and block['assumed_sill'] == 0
    assert block['origin']['width'] == 'plan_gap'
    assert passport.scheduled('D02', dict(row, gap=None))['origin']['width'] == 'schedule_unit'
    with pytest.raises(ValueError):
        passport.scheduled('W104', row)


def test_disputed_section_keeps_both_values():
    raw = dict(id='sample', level=1, wall='E', kind='window', gap=[1, 2],
               frame=[1.02, 1.98, 1.526, 2.087], section=[1.202, 2.112],
               flags=['section'], center_mm=0, width_mm=-40)
    row = passport.swedish(raw)
    assert row['sill'] == 1526 and row['section'] == [1202, 2112]
    assert row['width'] == 1000 and row['frame'][1] == 1980
    assert row['flags'] == ['section']


def test_card_must_match_source_revision_and_neutral_drawing():
    from tools.hybrid.fresh.screening import signature

    payload = {'views': [1, 2]}
    doc = {'hashes': {'pdf': 'original'}}
    key = signature(['v1', doc, payload])
    deck = dict(version='v1', cards={key: payload})
    assert passport.card(deck, {key: doc}, doc['hashes']) == key
    with pytest.raises(ValueError):
        passport.card(deck, {key: doc}, {'pdf': 'changed'})
    with pytest.raises(ValueError):
        passport.card(dict(deck, cards={key: {}}), {key: doc}, doc['hashes'])


def test_wrong_role_or_width_is_detected():
    block = dict(kind='glazed_door', side='W', level=0, id='d', offset=1200, width=900,
                 sill=0, height=2300)
    target = dict(kind='window', side='W', level=0, id='d', offset=1.2, width=.9,
                  sill=0, height=2.3)
    passport.compare_truth([block], [target], True)
    assert block['kind'] == 'glazed_door'
    for changed in [[], [dict(target, width=.92)], [target]*2, [dict(target, kind='door')]]:
        with pytest.raises(ValueError):
            passport.compare_truth([block], changed, True)
    with pytest.raises(ValueError):
        passport.compare_truth([block], [target], False)


def test_hash_check_before_read(tmp_path):
    p = tmp_path / 'record.json'
    p.write_text(json.dumps({'id': 'changed'}))
    with pytest.raises(ValueError):
        passport.verify(p, '0'*64)


def test_ifc_contour_uses_local_axes_and_mm():
    example = dict(id=22, level=1, side='W', kind='glass', wall=99, cut=98,
                   profile={'outline': [(3, 3.2), (3.4, 3.2), (4, 4), (3, 3.2)],
                            'rectangular': False},
                   offset=2, width=1, height=.8, flags=[], rooms=[])
    block = passport.ifc(example, 2.7)
    assert block['contour'][0] == [2500, 500]
    assert block['contour'][2] == [1500, 1300]
    with pytest.raises(ValueError):
        passport.compare_truth([block], [dict(id=22, level=1, side='W', kind='window',
                               offset=2, width=1, height=.8, sill=.5, contour=[])], False)


def test_plan_rows_reject_unexpected_dimensions_and_missing_empty_walls():
    row = dict(side='W', level=0, pitch=3, length=5, peak=3, edge=3, windows=[], doors=[])
    with pytest.raises(ValueError):
        passport.check_inputs([dict(row, answer=2)], [], False, False)
    with pytest.raises(ValueError):
        passport.check_inputs([row, row], [], False, False)
    with pytest.raises(ValueError):
        passport.consistent_shells([row], [])
