"""Проверка положения стекла и проёма по двоичным данным."""
import pytest
from shapely import box

from tools.hybrid.fresh.measured_check import opening_error, project, verify_wall


def test_local_coordinates_outside():
    point = [2, 1, -3]
    assert [project(s, point, (6, 10)) for s in 'SENW'] == [(2, 1), (3, 1), (4, 1), (7, 1)]


def test_block_width_and_plan_width_are_different():
    o = dict(unit=[860, 2500], width=880, offset=4920, sill=None, assumed_sill=0)
    assert opening_error(o, box(4.49, 0, 5.35, 2.5)) < 1e-8
    assert opening_error(o, box(4.48, 0, 5.36, 2.5)) == pytest.approx(10)


def test_plate_across_an_opening_fails_even_with_correct_blocks():
    expected = box(0, 0, 5, 3) - box(2, 0, 3, 2)
    walls = [box(0, 0, 2, 3), box(2, 2, 3, 3), box(3, 0, 5, 3)]
    assert verify_wall(expected, walls) == 0
    with pytest.raises(ValueError):
        verify_wall(expected, walls+[box(2, 0, 3, 2)])
    with pytest.raises(ValueError):
        verify_wall(expected, walls+[walls[0]])


def test_measured_metadata_keeps_sills_and_room_source():
    import json
    from pathlib import Path

    root = Path('docs/hybrid')
    report = json.loads((root/'measured-check.json').read_text())
    passports = json.loads((root/'passports.json').read_text())['projects']
    assert set(report) == {'lev2', 'lev3'}
    for key, data in report.items():
        assert data['passport'] == passports[key]['version']
        assert len(data['max_edge_um']) == passports[key]['count']
        assert max(data['max_edge_um'].values()) < 2
        assert set(data['wall_delta_mm2']) == set('SENW')
        assert max(data['wall_delta_mm2'].values()) < 50
        assert data['errors'] == data['warnings'] == data['infos'] == 0
    assert not report['lev2']['rooms']
    assert report['lev3']['rooms']['W104'] == 'Bathroom'
    assert set(report['lev3']['rooms']) == set(report['lev3']['max_edge_um'])
