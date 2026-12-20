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
    assert len(reproduce.expected_files()) == 47
    assert len(reproduce.extras()) >= 7
    assert 'logs/measure.log' in reproduce.extras()
    assert str(reproduce.ROOT/'viewer/screening.json') in reproduce.extras()


def test_environment_passes_no_host_tokens(monkeypatch, tmp_path):
    monkeypatch.setenv('SENTINEL_TOKEN', 'not-an-input')
    result = reproduce.environment(tmp_path)
    assert 'SENTINEL_TOKEN' not in result
    assert result['HOME'] == str(tmp_path)
    assert result['PYTHONNOUSERSITE'] == '1'
