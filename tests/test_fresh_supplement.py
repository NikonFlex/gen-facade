"""F31. Перенос между двумя изолированными прогонами."""
import json

import pytest

from tools.hybrid.fresh import measured_gallery, reproduce, supplement


def test_stages_and_immutable_baseline():
    assert reproduce.CONFIG['supplement'].split() == [
        'candidates', 'measured', 'measured_export', 'measured_check',
        'facade_check', 'measured_gallery']
    assert reproduce.invocation('measured_export')[0] == reproduce.NODE
    assert reproduce.invocation('facade_check')[0] == str(reproduce.GEOMETRY)
    assert reproduce.invocation('measured')[0] == str(reproduce.GEOMETRY)
    assert set(reproduce.CONFIG['extra_reports'].split()) == {
        'candidate-counts.json', 'measured-check.json', 'facade-check.json',
        'measured-gallery.json'}
    assert not set(reproduce.CONFIG["extra_reports"].split()).intersection(
        reproduce.CONFIG["direct"].split()
    )


def test_prior_run_must_be_complete_and_still_valid(tmp_path):
    p = tmp_path/'result'
    p.write_text('v1')
    hashes = reproduce.fingerprints(tmp_path, ['result'])
    valid = dict(actual=hashes, expected=hashes, changed={'inputs': []}, mismatch=[])
    check = tmp_path/'check.json'
    for patch in [{'expected': {}}, {'actual': {}}, {'changed': {'inputs': ['d']}},
                  {'mismatch': ['x']}]:
        check.write_text(json.dumps(valid | patch))
        with pytest.raises(ValueError):
            supplement.verify(tmp_path, hashes)
    check.write_text(json.dumps(valid))
    supplement.verify(tmp_path, hashes)
    p.write_text('v2')
    with pytest.raises(ValueError):
        supplement.verify(tmp_path, hashes)


def test_only_required_verified_assets_inherited(tmp_path):
    assets = supplement.inherited()
    assert len(assets) == 11
    assert not any('measured' in k or 'facade-check' in k for k in assets)
    assert {k.split('/')[-1] for k in assets if '/passports/' in k} == {'lev2.json', 'lev3.json'}
    assert 'tmp/hybrid/fresh/viewer/lev.json' in assets
    item = reproduce.ROOT/'passports/lev2.json'
    real = tmp_path/item
    real.parent.mkdir(parents=True)
    real.write_bytes(b'changed')
    with pytest.raises(ValueError):
        reproduce.stage(tmp_path, tmp_path/'other', {str(item): assets[str(item)]})


def test_stage_will_not_import_answers():
    inputs = supplement.sources()
    paths = {k for names in inputs.values() for k in names}
    assert not set(reproduce.CONFIG['extra_reports'].split()).intersection(paths)
    assert len(inputs[str(reproduce.ROOT)]) == 56
    assert 'lev/house3.pdf' in paths
    assert 'helsinki.tsv' in paths
    assert not any(p.endswith('.glb') for p in paths)


def test_measured_viewer_is_a_closed_list(tmp_path):
    names = measured_gallery.files()
    assert len(names) == 12
    assert 'index.html' in names and 'facade-check.json' in names
    assert not any(n.endswith(('.pdf', '.ifc', '.py', '.png')) for n in names)
    for name in names:
        (tmp_path/name).touch()
    measured_gallery.check(tmp_path)
    (tmp_path/'local.json').touch()
    with pytest.raises(ValueError):
        measured_gallery.check(tmp_path, partial=True)
    (tmp_path/'local.json').unlink()
    (tmp_path/'lev3.glb').unlink()
    with pytest.raises(ValueError):
        measured_gallery.check(tmp_path, partial=True)
    (tmp_path/'lev3.glb').symlink_to(tmp_path/'lev2.glb')
    with pytest.raises(ValueError):
        measured_gallery.check(tmp_path)


def test_refuse_symlink_directory_before_copy(tmp_path):
    link = tmp_path/'measured'
    link.symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(ValueError):
        measured_gallery.check(link, partial=True)


def test_reuse_never_replaces_inputs(tmp_path):
    source, dest = tmp_path/'from', tmp_path/'to'
    for folder in (source, dest):
        folder.mkdir()
    (source/'x').write_bytes(b'baseline')
    (dest/'x').write_bytes(b'new')
    with pytest.raises(FileExistsError):
        reproduce.copy_verified(source, dest, reproduce.fingerprints(source, ['x']))
    assert (dest/'x').read_bytes() == b'new'
