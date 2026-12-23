"""Build a self-contained offline ZIP for the gf#861 portfolio gallery.

Usage:
    python3 tools/hybrid/gf861/gallery/portable.py <gallery_dir> [out_zip]
"""

from __future__ import annotations

import re
import sys
import zipfile
from pathlib import Path

DEFAULT_ZIP_NAME = "GF861.zip"
MARKER_FILE = ".gf861-gallery"
REQUIRED_FILES = ("index.html", "style.css", "view.js", "gallery-index.js", "studio/index.html")
ZIP_LINK_RE = re.compile(r'\s*<a[^>]*\bid="download-zip"[^>]*>.*?</a>', re.DOTALL)


def collect_safe_files(gallery_dir: Path, zip_path: Path) -> list[tuple[Path, str]]:
    """Return (absolute_path, arcname) pairs after rejecting symlinks and escapes."""
    root = gallery_dir.resolve()
    resolved_zip = zip_path.resolve()
    found: list[tuple[Path, str]] = []
    for path in sorted(root.rglob("*")):
        if path.resolve() == resolved_zip or path.name == MARKER_FILE:
            continue
        if path.is_symlink():
            raise ValueError(f"Symlink forbidden in offline gallery ZIP: {path}")
        if not path.is_file():
            continue
        resolved = path.resolve()
        if root not in resolved.parents:
            raise ValueError(f"Path escapes gallery directory: {path}")
        arcname = path.relative_to(root).as_posix()
        found.append((resolved, arcname))
    return found


def offline_index_html(html: str) -> str:
    """Strip the self-download ZIP button inside the unpacked offline archive."""
    return ZIP_LINK_RE.sub("", html)


def build_zip(gallery_dir: Path, out_zip: Path | None = None) -> Path:
    """Pack index.html (offline), static assets, lazy JS chunks, SVGs, and Studio 3.7."""
    root = Path(gallery_dir).resolve()
    for rel in REQUIRED_FILES:
        candidate = root / rel
        if candidate.is_symlink():
            raise ValueError(f"Symlink forbidden in required file: {candidate}")
        if not candidate.is_file():
            raise FileNotFoundError(f"Missing required gallery file: {candidate}")

    zip_path = Path(out_zip).resolve() if out_zip else root / DEFAULT_ZIP_NAME
    entries = collect_safe_files(root, zip_path)
    zip_path.parent.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for file_path, arcname in entries:
            if arcname == "index.html":
                html = offline_index_html(file_path.read_text(encoding="utf-8"))
                archive.writestr("index.html", html)
            else:
                archive.write(file_path, arcname=arcname)
    return zip_path


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("Usage: python3 portable.py <gallery_dir> [out_zip]", file=sys.stderr)
        return 2
    gallery_dir = Path(argv[1])
    out_zip = Path(argv[2]) if len(argv) >= 3 else None
    zip_path = build_zip(gallery_dir, out_zip)
    print(f"GF861 offline ZIP written: {zip_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
