"""Unit tests for offline GF6 gallery packager."""

import http.client
import importlib.util
import subprocess
import sys
import threading
import zipfile
from pathlib import Path

import pytest

from tools.hybrid.gf6 import pack

SCRIPT_FILES = (
    "app.mjs",
    "schema.mjs",
    "state.mjs",
    "trajectory.mjs",
    "viewport.mjs",
    "windiff.mjs",
)


def _make_site(root: Path, *, with_brief: bool = False) -> Path:
    site = root / "web"
    (site / "studio").mkdir(parents=True)
    (site / "pilot" / "studio").mkdir(parents=True)
    (site / "index.html").write_text("<html><body>gallery</body></html>\n", encoding="utf-8")
    (site / "styles.css").write_text("body { margin: 0; }\n", encoding="utf-8")
    (site / "data.json").write_text('{"houses": []}\n', encoding="utf-8")
    for name in SCRIPT_FILES:
        (site / name).write_text(f"// {name}\nexport const ok = true;\n", encoding="utf-8")
    (site / "studio" / "index.html").write_text("<html>studio</html>\n", encoding="utf-8")
    if with_brief:
        (site / "brief.pdf").write_bytes(b"%PDF-1.4 test")
    # Forbidden extras that must never enter show.zip.
    (site / "debug.js").write_text("console.log('debug');\n", encoding="utf-8")
    (site / "show.zip").write_bytes(b"old-zip")
    (site / "raw.json").write_text('{"secret": true}\n', encoding="utf-8")
    (site / "notes.txt").write_text("do not pack\n", encoding="utf-8")
    (site / "pilot" / "index.html").write_text("dup\n", encoding="utf-8")
    (site / "pilot" / "studio" / "index.html").write_text("dup\n", encoding="utf-8")
    (site / "studio" / "extra.mjs").write_text("bad\n", encoding="utf-8")
    return site


def test_pack_whitelist_and_excludes_extras(tmp_path: Path) -> None:
    site = _make_site(tmp_path, with_brief=True)
    out = tmp_path / "out" / "show.zip"
    written = pack.build_archive(site, out)
    assert out == written and out.is_file()

    with zipfile.ZipFile(out) as archive:
        names = set(archive.namelist())
        expected = {
            "README.txt",
            "start.py",
            "site/index.html",
            "site/styles.css",
            "site/data.json",
            "site/brief.pdf",
            "site/studio/index.html",
            *(f"site/{name}" for name in SCRIPT_FILES),
        }
        assert names == expected
        assert "site/debug.js" not in names
        readme = archive.read("README.txt").decode("utf-8")
        assert "start.py" in readme and "Python 3.9+" in readme
        assert "WebGL" in readme and "автономна" in readme
        assert "PDF" in readme and "вход" in readme
        assert "pilot" not in " ".join(names)


def test_pack_without_optional_brief(tmp_path: Path) -> None:
    site = _make_site(tmp_path, with_brief=False)
    out = tmp_path / "show.zip"
    pack.build_archive(site, out)
    with zipfile.ZipFile(out) as archive:
        assert "site/brief.pdf" not in archive.namelist()
        assert "site/index.html" in archive.namelist()


def test_pack_fails_when_required_file_missing(tmp_path: Path) -> None:
    site = _make_site(tmp_path)
    (site / "studio" / "index.html").unlink()
    with pytest.raises(FileNotFoundError, match="studio/index.html"):
        pack.build_archive(site, tmp_path / "show.zip")


@pytest.mark.parametrize("missing", SCRIPT_FILES)
def test_pack_fails_when_required_script_missing(tmp_path: Path, missing: str) -> None:
    site = _make_site(tmp_path)
    (site / missing).unlink()
    with pytest.raises(FileNotFoundError, match=missing):
        pack.build_archive(site, tmp_path / "show.zip")


def test_pack_rejects_symlink_studio_dir(tmp_path: Path) -> None:
    site = _make_site(tmp_path)
    real_studio = tmp_path / "real_studio"
    real_studio.mkdir()
    (real_studio / "index.html").write_text("<html>studio</html>\n", encoding="utf-8")
    (site / "studio" / "index.html").unlink()
    (site / "studio" / "extra.mjs").unlink()
    (site / "studio").rmdir()
    (site / "studio").symlink_to(real_studio, target_is_directory=True)
    with pytest.raises(FileNotFoundError, match="studio"):
        pack.build_archive(site, tmp_path / "show.zip")


def test_start_py_serves_only_site_with_mjs_mime(tmp_path: Path) -> None:
    site = _make_site(tmp_path)
    out = tmp_path / "show.zip"
    pack.build_archive(site, out)
    extracted = tmp_path / "unpacked"
    with zipfile.ZipFile(out) as archive:
        archive.extractall(extracted)

    spec = importlib.util.spec_from_file_location("gf6_start", extracted / "start.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    server = module.create_server(extracted / "site")
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/app.mjs")
        resp = conn.getresponse()
        body = resp.read()
        ctype = resp.getheader("Content-Type", "")
        assert resp.status == 200
        assert "javascript" in ctype.lower()
        assert b"export const ok" in body

        conn.request("GET", "/index.html")
        resp2 = conn.getresponse()
        assert resp2.status == 200
        resp2.read()

        # Parent directory must not be exposed.
        conn.request("GET", "/../README.txt")
        resp3 = conn.getresponse()
        assert resp3.status in (403, 404)
        resp3.read()
        conn.close()
    finally:
        server.shutdown()
        server.server_close()


def test_cli_builds_archive(tmp_path: Path) -> None:
    site = _make_site(tmp_path)
    out = tmp_path / "cli-show.zip"
    proc = subprocess.run(  # noqa: S603 - fixed local python module invocation
        [sys.executable, "-m", "tools.hybrid.gf6.pack", "--site", str(site), "--out", str(out)],
        capture_output=True,
        text=True,
        check=True,
    )
    assert out.is_file()
    assert str(out) in proc.stdout
