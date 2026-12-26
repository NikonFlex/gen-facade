import zipfile

from tools.hybrid.gf863.gallery import build


def test_portable_only_assets(tmp_path):
    (tmp_path / "index.html").write_text('<a id="download" href="GF863.zip">ZIP</a>OK')
    (tmp_path / "bad.js").symlink_to(tmp_path / "index.html")
    (tmp_path / "ignored.pt").write_text("private")
    build.zip_site(tmp_path)
    with zipfile.ZipFile(tmp_path / "GF863.zip") as z:
        assert z.namelist() == ["index.html"]
        assert z.read("index.html") == b"OK"


def test_repair_rates_by_house():
    a = [dict(attempts=1, accepted_recovered=1), dict(attempts=5, accepted_recovered=2)]
    b = [dict(attempts=1, accepted_recovered=0), dict(attempts=5, accepted_recovered=2)]
    out = build.rate_difference(a, b)
    assert out["mean"] == 1 / 6 and out["lo"] == 0 and out["hi"] == 1
