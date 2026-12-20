"""Проверка содержимого автономного просмотра без доступа к первичным PDF."""
import base64
import json
import re

import pytest

from tools.hybrid.fresh import portable
from tools.hybrid.fresh.reproduce import DOC


def test_offline_assets_are_exact_and_tagged(tmp_path):
    inputs = json.loads((DOC/'measured-gallery.json').read_text())
    for name in inputs:
        (tmp_path/name).write_text('unknown')
    with pytest.raises(ValueError):
        portable.verify(tmp_path, inputs)


def test_extra_assets_are_not_allowed(tmp_path):
    (tmp_path/'unexpected.pdf').touch()
    with pytest.raises(ValueError):
        portable.verify(tmp_path, {})


def test_embedded_models_are_separate_and_reversible():
    payload = bytes(range(256))
    for mime in ('model/gltf-binary', 'application/json'):
        uri = portable.data(mime, payload)
        assert uri.startswith('data:'+mime+';base64,')
        assert base64.b64decode(uri.split(',')[1], validate=True) == payload


def test_module_links_resolved_without_files():
    text = "import {A} from './three.module.js';"
    assert re.search(r"from 'three.module.js'", portable.remap(text))
    with pytest.raises(ValueError):
        portable.remap("import {A} from './unknown.js';")
