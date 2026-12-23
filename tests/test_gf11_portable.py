import json
import zipfile

import pytest

from tools.hybrid.gf11 import portable


def test_only_shown_files_and_no_escape(tmp_path):
    gallery = tmp_path / "web"
    out = tmp_path / "pack.zip"
    (gallery / "houses").mkdir(parents=True)
    for f in ("index.html", "view.js", "style.css", "houses/one.svg", "houses/two.svg",
              "houses/unused.svg"):
        (gallery / f).write_text("data")
    card = dict(views=dict(sheet="houses/one.svg", wall="houses/two.svg"))
    data = dict(houses=[dict(left=card, right=None)])
    script = gallery / "gallery-data.js"
    script.write_text("globalThis.GF11_DATA = " + json.dumps(data) + ";\n")
    portable.pack(gallery, out)
    with zipfile.ZipFile(out) as archive:
        assert len(archive.namelist()) == 6
        assert set(card["views"].values()).issubset(archive.namelist())
        assert "houses/unused.svg" not in archive.namelist()
    card["views"]["sheet"] = "houses/../../one.svg"
    script.write_text("globalThis.GF11_DATA = " + json.dumps(data) + ";\n")
    with pytest.raises(ValueError):
        portable.pack(gallery, out)


def test_pack_includes_only_before_after_drawings(tmp_path):
    pair = dict(views=dict(sheet="houses/before.svg", wall="houses/after.svg"))
    data = dict(houses=[dict(left=None, right=None, compare=dict(left=pair, right=pair))])
    (tmp_path / "houses").mkdir()
    for f in ("index.html", "view.js", "style.css", *pair["views"].values()):
        (tmp_path / f).write_text("data")
    (tmp_path / "gallery-data.js").write_text("globalThis.GF11_DATA = " + json.dumps(data) + ";\n")
    assert portable.pack(tmp_path, tmp_path / "pack.zip") == 2
