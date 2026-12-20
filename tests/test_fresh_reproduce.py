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
    assert len(reproduce.expected_files()) == 59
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


def test_gallery_is_explicit_and_no_unregistered_files(tmp_path):
    from tools.hybrid.fresh import gallery

    expected = gallery.viewer_files()
    assert {'study.html', 'cottage.glb', 'ramirans.jpg', 'workshop/projects.json'} <= expected
    assert not any(name.endswith(('.pdf', '.ifc', '.py', '.npz')) for name in expected)
    for name in expected:
        (tmp_path/name).parent.mkdir(exist_ok=True, parents=True)
        (tmp_path/name).write_bytes(b'test')
    gallery.check(tmp_path)
    (tmp_path/'local.json').touch()
    with pytest.raises(ValueError):
        gallery.check(tmp_path)
    (tmp_path/'local.json').unlink()
    (tmp_path/'study.html').unlink()
    with pytest.raises(ValueError):
        gallery.check(tmp_path)


def test_late_stages_have_results_and_runtimes():
    config = reproduce.CONFIG
    names = config['finish'].split()
    assert names.index('od_types') < names.index('type_scores') < names.index('type_pairs')
    assert names.index('gallery') < names.index('glb_check') < names.index('gallery_check')
    for s in ('opening-types.tsv', 'opening-type-datum.json', 'opening-type-pairs.json',
              'glb-check.json', 'trace-check.json', 'gallery-check.json'):
        assert str(reproduce.DOC/s) in reproduce.expected_files()
    assert reproduce.invocation('od_types')[0] == str(reproduce.GEOMETRY)
    assert reproduce.invocation('gallery')[0] == str(reproduce.GEOMETRY)
    assert reproduce.invocation('glb_check')[0] == reproduce.NODE
    assert reproduce.invocation('trace_audit')[0] == reproduce.NODE


def test_reject_modified_archives(tmp_path):
    from tools.hybrid.fresh import glb_assets

    package = tmp_path/'bad.tgz'
    package.write_bytes(b'wrong')
    with pytest.raises(ValueError):
        glb_assets.prepare(package, tmp_path)
    with pytest.raises(ValueError):
        glb_assets.validator(package, tmp_path)


def test_gallery_refuses_symlink_root_and_assets(tmp_path):
    from tools.hybrid.fresh import gallery

    root = tmp_path/'viewer'
    root.mkdir()
    link = tmp_path/'alias'
    link.symlink_to(root, target_is_directory=True)
    for name in gallery.GENERATED.split():
        (root/name).parent.mkdir(exist_ok=True, parents=True)
        (root/name).touch()
    gallery.check(root, partial=True)
    with pytest.raises(ValueError):
        gallery.check(link, partial=True)
    (root/'study.html').symlink_to(tmp_path/'other.html')
    with pytest.raises(ValueError):
        gallery.check(root, partial=True)
