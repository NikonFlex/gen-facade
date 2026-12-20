"""Чистый повтор только из списка первичных источников новой серии."""
from pathlib import Path

import pytest

from tools.hybrid.fresh import reproduce


def test_replay_does_not_preload_expected_or_unknown_files(tmp_path):
    base = tmp_path / 'base'
    base.mkdir()
    (base/'source').write_bytes(b'original')
    (base/'target').write_bytes(b'expected')
    dest = tmp_path/'dest'
    expected = reproduce.fingerprints(base, ['source'])
    reproduce.stage(base, dest, expected)
    assert (dest/'source').read_bytes() == b'original'
    assert not (dest/'target').exists()
    (dest/'source').write_bytes(b'changed')
    assert (base/'source').read_bytes() == b'original'
    assert reproduce.compare(dest, expected) == ['source']
    with pytest.raises(ValueError):
        reproduce.stage(base, tmp_path/'other', {'source': 'bad'})


@pytest.mark.parametrize('bad', ['../source', '/absolute', 'folder/../../source'])
def test_names_stay_local(tmp_path, bad):
    with pytest.raises(ValueError):
        reproduce.fingerprints(tmp_path, [bad])


def test_missing_reports_and_reused_directory_fail(tmp_path):
    assert reproduce.compare(tmp_path, {'report': 'x'}) == ['report']
    with pytest.raises(FileExistsError):
        reproduce.stage(Path('.'), tmp_path, {})


def test_expected_checks_cover_inputs_and_views():
    assert len(reproduce.expected_files()) == 53
    assert len(reproduce.extras()) == 45
    assert 'logs/measure.log' in reproduce.extras()
    assert str(reproduce.ROOT/'viewer/screening.json') in reproduce.extras()


def test_environment_passes_no_host_tokens(monkeypatch, tmp_path):
    monkeypatch.setenv('SENTINEL_TOKEN', 'not-an-input')
    result = reproduce.environment(tmp_path)
    assert 'SENTINEL_TOKEN' not in result
    assert result['HOME'] == str(tmp_path)
    assert result['PYTHONNOUSERSITE'] == '1'


def test_replay_includes_geometry_edits_and_ramirans():
    expected = reproduce.expected_files()
    checks = reproduce.extras()
    reports = ('grouping.json edits-plans.tsv edits-projected.tsv edits-twins.tsv '
               'edit-replay.json ramirans.json')
    for name in reports.split():
        assert str(reproduce.DOC/name) in expected
    demo = str(reproduce.ROOT/'viewer/grouping.json')
    assert checks[demo] == expected['docs/hybrid/grouping.json']
    assert str(reproduce.ROOT/'viewer/edit-steps.json') in checks
    assert 'csic/6118.pdf' in reproduce.CONFIG['originals'].split()
    assert 'csic.tsv' in reproduce.CONFIG['registries'].split()
    steps = reproduce.CONFIG['main'].split()
    for source in ('edit_budget', 'edit_slopes', 'workshop_inputs'):
        assert steps.index(source) < steps.index('edit_replay') < steps.index('edit_demo')
    for name in ('edit_replay', 'edit_demo'):
        assert reproduce.invocation(name) == [reproduce.NODE, str(reproduce.CODE/(name+'.mjs'))]
    assert reproduce.invocation('ramirans')[0] == str(reproduce.GEOMETRY)
