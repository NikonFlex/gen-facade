from pathlib import Path

import pytest

from tools.hybrid.gf861.v2.gallery import site


def gallery(root: Path):
    folder = root / "gallery"
    folder.mkdir(parents=True)
    (folder / "GF861.zip").write_bytes(b"zip")
    (folder / "index.html").write_text('<a id="download-zip">ZIP</a>')
    return folder


def test_switch_keeps_old_site_and_serves_only_gallery(tmp_path):
    old = tmp_path / "gf861"
    new = tmp_path / "gf861-v2"
    prev, now = gallery(old), gallery(new)
    public = old / "public"
    public.symlink_to("gallery")
    site.publish(tmp_path)
    assert (public / "v2").resolve() == now
    assert (public / "GF861.zip").read_bytes() == b"zip"
    assert 'href="v2/"' in (public / "index.html").read_text()
    assert "v2/" not in (prev / "index.html").read_text()
    assert not (public / "v2/raw").exists()
    site.publish(tmp_path)
    assert (public / "index.html").read_text().count('href="v2/"') == 1


def test_no_overwriting_unrelated_public_dir(tmp_path):
    (tmp_path / "gf861/public").mkdir(parents=True)
    with pytest.raises(ValueError):
        site.publish(tmp_path)
