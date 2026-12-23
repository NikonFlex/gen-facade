"""Offline ZIP packer for gf#861 v0.2 gallery, reusing v0.1 safe file checks.

Usage:
    python3 tools/hybrid/gf861/v2/gallery/pack_zip.py <gallery_dir> [out_zip]
"""

from __future__ import annotations

import importlib.util
import re
import sys
import zipfile
from pathlib import Path

V1_PORTABLE = Path(__file__).resolve().parents[2] / "gallery" / "portable.py"
V1_SWITCH_RE = re.compile(r'\s*<a[^>]*\bid="v1-switch-link"[^>]*>.*?</a>', re.DOTALL)


def load_v1_portable():
    spec = importlib.util.spec_from_file_location("gf861_v1_portable", V1_PORTABLE)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load v0.1 portable helper: {V1_PORTABLE}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def v2_offline_index_html(html: str, v1_portable) -> str:
    """Remove both online ZIP link and online ../index.html link to v0.1."""
    cleaned = v1_portable.offline_index_html(html)
    return V1_SWITCH_RE.sub("", cleaned)


def build_v2_zip(gallery_dir: Path, out_zip: Path | None = None) -> Path:
    v1_portable = load_v1_portable()
    root = Path(gallery_dir).resolve()
    for rel in v1_portable.REQUIRED_FILES:
        candidate = root / rel
        if candidate.is_symlink():
            raise ValueError(f"Symlink forbidden in required file: {candidate}")
        if not candidate.is_file():
            raise FileNotFoundError(f"Missing required gallery file: {candidate}")

    zip_path = Path(out_zip).resolve() if out_zip else root / v1_portable.DEFAULT_ZIP_NAME
    entries = v1_portable.collect_safe_files(root, zip_path)
    zip_path.parent.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for file_path, arcname in entries:
            if arcname == "index.html":
                html = v2_offline_index_html(file_path.read_text(encoding="utf-8"), v1_portable)
                archive.writestr("index.html", html)
            else:
                archive.write(file_path, arcname=arcname)
    return zip_path


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("Usage: python3 pack_zip.py <gallery_dir> [out_zip]", file=sys.stderr)
        return 2
    gallery_dir = Path(argv[1])
    out_zip = Path(argv[2]) if len(argv) >= 3 else None
    zip_path = build_v2_zip(gallery_dir, out_zip)
    print(f"GF861 v0.2 offline ZIP written: {zip_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
