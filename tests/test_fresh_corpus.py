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
