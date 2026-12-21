"""Приёмка пакета для просмотра до публикации."""

from zipfile import ZipFile

import pytest

from tools.hybrid.fresh.corpus33 import release


def test_relabel():
    card = dict(floors=2, applied=[1], skipped=[2], openings=10, neighbours=1)
    scene = dict(house=card.copy(), neighbours=[{"id": "B"}], mode="garden", garden={"items": 5})
    release.check_scene(card, scene)
    for mutation in ({"floors": 3}, {"applied": [2]}, {"neighbours": 0}):
        with pytest.raises(ValueError):
            release.check_scene(card | mutation, scene)
    with pytest.raises(ValueError):
        release.check_scene(card, scene | {"garden": None})


def test_verify(tmp_path):
    file = tmp_path / "project.yaml"
    file.write_text("document: G1")
    out = tmp_path / "first.zip"
    release.pack(tmp_path, [file], out)
    release.verify(out)
    with ZipFile(out) as archive:
        manifest = archive.read("manifest.json")
    with ZipFile(out, "w") as archive:
        archive.writestr("manifest.json", manifest)
        archive.writestr(file.name, "document: I1")
    with pytest.raises(ValueError):
        release.verify(out)
