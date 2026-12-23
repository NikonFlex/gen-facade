"""Build a self-contained offline ZIP for the GF9.1 interactive gallery.

Usage:
    python3 -m tools.hybrid.gf91.portable
"""

from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path

DEFAULT_GALLERY = Path("outputs/gf91/gallery")
DEFAULT_ZIP_NAME = "GF91.zip"
STATIC_ASSETS = ("style.css", "view.js")
ZIP_LINK_RE = re.compile(r'\s*<a[^>]*\bid="download-zip"[^>]*>.*?</a>', re.DOTALL)
VIEW_SCRIPT_TAG = '<script src="view.js"></script>'
DATA_SCRIPT_TAG = '<script src="gallery-data.js"></script>'


def collect_svg_paths(data: dict) -> list[str]:
    """Return sorted unique relative SVG paths referenced by gallery.json."""
    found: set[str] = set()
    for job in data.get("jobs", []):
        for method in job.get("methods", {}).values():
            svg = method.get("svg")
            if isinstance(svg, str) and svg:
                found.add(svg.replace("\\", "/"))
            for view_path in (method.get("views") or {}).values():
                if isinstance(view_path, str) and view_path:
                    found.add(view_path.replace("\\", "/"))
    return sorted(found)


def offline_index_html(html: str) -> str:
    """Remove online ZIP link and inject gallery-data.js before view.js."""
    cleaned = ZIP_LINK_RE.sub("", html)
    if VIEW_SCRIPT_TAG not in cleaned:
        raise ValueError(f"Missing {VIEW_SCRIPT_TAG} in index.html")
    return cleaned.replace(VIEW_SCRIPT_TAG, f"{DATA_SCRIPT_TAG}\n  {VIEW_SCRIPT_TAG}", 1)


def _safe_child(root: Path, rel_path: str) -> Path:
    resolved_root = root.resolve()
    candidate = (resolved_root / rel_path).resolve()
    if resolved_root not in candidate.parents:
        raise ValueError(f"Asset escapes gallery directory: {rel_path}")
    if not candidate.is_file():
        raise FileNotFoundError(f"Referenced asset not found: {candidate}")
    return candidate


def build_zip(gallery_dir: Path = DEFAULT_GALLERY, out_zip: Path | None = None) -> Path:
    """Pack index.html, static assets, gallery-data.js, and referenced SVGs."""
    gallery_dir = Path(gallery_dir)
    zip_path = Path(out_zip) if out_zip is not None else gallery_dir / DEFAULT_ZIP_NAME
    json_path = gallery_dir / "gallery.json"
    raw_json = json_path.read_text(encoding="utf-8")
    data = json.loads(raw_json)
    svg_paths = collect_svg_paths(data)
    index_html = offline_index_html((gallery_dir / "index.html").read_text(encoding="utf-8"))
    data_js = f"globalThis.GF91_DATA = {raw_json};\n"

    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("index.html", index_html)
        zf.writestr("gallery-data.js", data_js)
        for name in STATIC_ASSETS:
            zf.write(_safe_child(gallery_dir, name), arcname=name)
        for rel in svg_paths:
            zf.write(_safe_child(gallery_dir, rel), arcname=rel)
    return zip_path


def main() -> int:
    zip_path = build_zip()
    print(f"GF9.1 portable ZIP written: {zip_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
