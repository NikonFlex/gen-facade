"""F28. Неполные документы, несогласие и источник не подменяют допуск."""
from copy import deepcopy

import pytest

from tools.hybrid.fresh import candidates


def test_register_classifies_every_case_once():
    rows = candidates.read('candidate-ledger')
    report = candidates.audit(rows)
    assert sum(report['routes'].values()) == len(rows)
    assert set(report['passports']) == {'kit', 'skr', 'lev2', 'lev3'}
    assert report['basis'] == 'desk'
    assert not {'admit', 'positive', 'train'} & report['routes'].keys()
    assert set(report['next']) == {'lev2', 'lev3'}
    assert report['next_families'] == ['lev-tasmanian']
    for group in ({'lev2', 'lev3'}, {'skr', 'skr-wing'}, {'ARK1A', 'ARK3A'},
                  {'house1', 'house2', 'house5', 'house6'}, {'th8x8', 'th8x16', 'th8x20'}):
        assert len({r['family'] for r in rows if r['id'] in group}) == 1


@pytest.mark.parametrize('bad', ['duplicate', 'missing', 'split', 'admit', 'promote', 'opinion'])
def test_bad_entry_fails(bad):
    rows = candidates.read('candidate-ledger')
    item = next(r for r in rows if r['id'] == 'ARK3A')
    if bad == 'duplicate':
        rows.append(deepcopy(item))
    elif bad == 'missing':
        rows.remove(item)
    elif bad == 'split':
        item['family'] += '-extra'
    elif bad == 'admit':
        item['route'] = 'train'
    elif bad == 'promote':
        item['route'] = 'next'
    elif bad == 'opinion':
        item['design'] = 'human_approved'
    with pytest.raises(ValueError):
        candidates.audit(rows)


def test_checks_raw_and_passport_links(tmp_path):
    src = tmp_path/'s.pdf'
    src.write_bytes(b'wrong')
    with pytest.raises(ValueError):
        candidates.verify_files({'skr': {'s.pdf': '0'*64}}, tmp_path)
    passports = candidates.passports()
    projects = candidates.documents()
    passports['lev2']['sha256']['pdf'] = '0'*64
    with pytest.raises(ValueError):
        candidates.bind(passports, projects)


def test_registry_has_no_votes_or_training_labels():
    rows = candidates.read('candidate-ledger')
    assert all(r['basis'] == 'desk' for r in rows)
    for field in ('human_reviews', 'train', 'admitted'):
        changed = deepcopy(rows)
        changed[0][field] = '1'
        with pytest.raises(ValueError):
            candidates.audit(changed)


def test_same_document_cannot_split_cases(monkeypatch):
    docs = candidates.documents()
    docs['ARK3A']['other.pdf'] = next(iter(docs['ARK1A'].values()))
    monkeypatch.setattr(candidates, 'documents', lambda: docs)
    with pytest.raises(ValueError):
        candidates.audit(candidates.read('candidate-ledger'))
