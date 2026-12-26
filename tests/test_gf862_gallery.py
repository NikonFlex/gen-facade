"""Public bundle is derived from measurements and must be portable."""

import zipfile

from tools.hybrid.gf862.gallery import build


def test_reduced_vectors_preserve_geometry():
    window = dict(x=1.2, y=0.9, w=1.4, h=1.5, shape="arch", floor=0, row=3)
    w = dict(belt=0.35, spacing_mm=60, windows=[window])
    metrics = dict(errors=[dict(code="pier", rows=[1, 3])], full=False, valid=False, beyond=True)
    s = build.compact(dict(walls=[w], metrics=metrics, tokens=["secret"]))
    assert s["walls"][0] == [60, 0.35, [[1.2, 0.9, 1.4, 1.5, "arch", 0, 3]]]
    assert s["failed"] == [1, 3]
    assert "tokens" not in s


def test_archive(tmp_path):
    (tmp_path / "index.html").write_text('<a id="download" href="GF862.zip">ZIP</a><p>ok</p>')
    (tmp_path / "secret").symlink_to(tmp_path / "index.html")
    build.archive(tmp_path)
    with zipfile.ZipFile(tmp_path / "GF862.zip") as z:
        assert z.namelist() == ["index.html"]
        assert z.read("index.html") == b"<p>ok</p>"


def test_report_offline_links(tmp_path, monkeypatch):
    monkeypatch.setattr(build, "DOC", tmp_path)
    monkeypatch.setattr(build, "WEB", tmp_path)
    url = "https://nikusya-vps--8861.getbb.app/gf862/"
    (tmp_path / "results.md").write_text(f"[Дома]({url}) [Метод](protocol.md)")
    (tmp_path / "protocol.md").write_text("[Задача](../../tasks/gf-0862.md)")
    build.report()
    assert 'href="index.html">Дома' in (tmp_path / "results.html").read_text()
    assert 'href="protocol.html"' in (tmp_path / "results.html").read_text()
    assert "issues/862" in (tmp_path / "protocol.html").read_text()
