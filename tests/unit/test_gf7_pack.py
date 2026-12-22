"""Тесты упаковщика офлайн-демонстрации GF7 (только синтетика)."""

import zipfile
from pathlib import Path

import pytest

import tools.hybrid.gf6.pack
from tools.hybrid.gf7 import pack


def _populate_site(root: Path, *, include_pdf: bool = False) -> None:
    for rel in tools.hybrid.gf6.pack.REQUIRED_FILES:
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f"ok:{rel}", encoding="utf-8")
    if include_pdf:
        (root / "brief.pdf").write_bytes(b"%PDF-1.4 synthetic")


def test_build_archive_includes_main_transfer_fine_and_brief_pdf(tmp_path: Path) -> None:
    site = tmp_path / "web"
    out = site / "show.zip"
    _populate_site(site, include_pdf=True)
    _populate_site(site / "transfer", include_pdf=False)
    _populate_site(site / "fine", include_pdf=False)
    # Working files and logs must be excluded
    (site / "debug.log").write_text("secret log", encoding="utf-8")
    (site / "brief.html").write_text("<html></html>", encoding="utf-8")
    (site / "transfer" / "raw.json").write_text("{}", encoding="utf-8")
    (site / "fine" / "rows.sha256").write_text("abc", encoding="utf-8")

    written = pack.build_archive(site, out)
    assert written == out
    with zipfile.ZipFile(out, "r") as zf:
        names = set(zf.namelist())
        assert "README.txt" in names
        assert "start.py" in names
        assert "site/brief.pdf" in names
        for rel in tools.hybrid.gf6.pack.REQUIRED_FILES:
            assert f"site/{rel}" in names
            assert f"site/transfer/{rel}" in names
            assert f"site/fine/{rel}" in names
        for excluded in (
            "site/debug.log",
            "site/brief.html",
            "site/transfer/raw.json",
            "site/fine/rows.sha256",
            "site/show.zip",
        ):
            assert excluded not in names
        start_src = zf.read("start.py").decode("utf-8")
        assert "GF7" in start_src
        assert "GF6" not in start_src
        readme = zf.read("README.txt").decode("utf-8")
        assert "GF7" in readme
        assert "transfer" in readme
        assert "fine" in readme
        assert "brief.pdf" in readme


def test_build_archive_requires_brief_pdf_in_main_site(tmp_path: Path) -> None:
    site = tmp_path / "web"
    _populate_site(site, include_pdf=False)
    _populate_site(site / "transfer")
    _populate_site(site / "fine")
    with pytest.raises(FileNotFoundError, match="brief.pdf"):
        pack.build_archive(site, site / "show.zip")


def test_build_archive_requires_transfer_and_fine_subfolders(tmp_path: Path) -> None:
    site = tmp_path / "web"
    _populate_site(site, include_pdf=True)
    _populate_site(site / "transfer")
    with pytest.raises(FileNotFoundError):
        pack.build_archive(site, site / "show.zip")


def test_build_archive_with_reference_flag(tmp_path: Path) -> None:
    site = tmp_path / "web"
    _populate_site(site, include_pdf=True)
    _populate_site(site / "transfer")
    _populate_site(site / "fine")
    _populate_site(site / "reference")
    _populate_site(site / "reference" / "transfer")
    _populate_site(site / "reference" / "fine")
    (site / "comparison.pdf").write_bytes(b"%PDF-1.4 cmp")
    (site / "example.pdf").write_bytes(b"%PDF-1.4 example")
    (site / "reference" / "extra.log").write_text("noise", encoding="utf-8")

    # Without --reference: reference/, comparison.pdf and example.pdf are NOT included
    no_ref = site / "no_ref.zip"
    pack.build_archive(site, no_ref, include_reference=False)
    with zipfile.ZipFile(no_ref, "r") as zf:
        names = set(zf.namelist())
        assert not any(n.startswith("site/reference/") for n in names)
        assert "site/comparison.pdf" not in names
        assert "site/example.pdf" not in names

    # With --reference: includes all 3 reference subfolders + optional PDFs if present
    with_ref = site / "with_ref.zip"
    pack.build_archive(site, with_ref, include_reference=True)
    with zipfile.ZipFile(with_ref, "r") as zf:
        names = set(zf.namelist())
        assert "site/brief.pdf" in names
        assert "site/comparison.pdf" in names
        assert "site/example.pdf" in names
        assert "site/reference/extra.log" not in names
        for rel in tools.hybrid.gf6.pack.REQUIRED_FILES:
            assert f"site/reference/{rel}" in names
            assert f"site/reference/transfer/{rel}" in names
            assert f"site/reference/fine/{rel}" in names
        readme = zf.read("README.txt").decode("utf-8")
        assert "INT8" in readme
        assert "reference" in readme
        assert "site/example.pdf" in readme and "слайд" in readme
        assert "site/comparison.pdf" in readme and "site/brief.pdf" in readme
        assert "мелкие сдвиги" in readme and "h09" in readme
        assert "три карточки" in readme


def test_build_archive_skips_symlink_example_pdf(tmp_path: Path) -> None:
    site = tmp_path / "web"
    _populate_site(site, include_pdf=True)
    _populate_site(site / "transfer")
    _populate_site(site / "fine")
    _populate_site(site / "reference")
    _populate_site(site / "reference" / "transfer")
    _populate_site(site / "reference" / "fine")
    real_pdf = tmp_path / "secret.pdf"
    real_pdf.write_bytes(b"%PDF-1.4 secret")
    (site / "example.pdf").symlink_to(real_pdf)

    out = site / "with_ref.zip"
    pack.build_archive(site, out, include_reference=True)
    with zipfile.ZipFile(out, "r") as zf:
        assert "site/example.pdf" not in zf.namelist()


def test_build_archive_with_reference_missing_subfolder_fails(tmp_path: Path) -> None:
    site = tmp_path / "web"
    _populate_site(site, include_pdf=True)
    _populate_site(site / "transfer")
    _populate_site(site / "fine")
    _populate_site(site / "reference")
    with pytest.raises(FileNotFoundError):
        pack.build_archive(site, site / "show.zip", include_reference=True)
