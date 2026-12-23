"""Pack only the drawings referenced by the gallery for local offline review."""

import json
import zipfile
from pathlib import Path

ASSETS = {"index.html", "style.css", "view.js", "gallery-data.js"}
ROOT = Path("outputs/gf11/gallery")


def files(data):
    for house in data["houses"]:
        for pair in (house, house.get("compare") or {}):
            for side in ("left", "right"):
                card = pair.get(side)
                if card:
                    yield from card["views"].values()


def pack(gallery, out):
    source = (gallery / "gallery-data.js").read_text()
    data = json.loads(source.removeprefix("globalThis.GF11_DATA = ").strip().removesuffix(";"))
    drawings = set(files(data))
    for f in drawings:
        if Path(f).parent != Path("houses") or not f.endswith(".svg"):
            raise ValueError(f)
        if (gallery / f).resolve().parent != gallery.resolve() / "houses":
            raise ValueError(f)
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(ASSETS | drawings):
            archive.write(gallery / name, name)
    return len(drawings)


if __name__ == "__main__":
    print("GF11.zip drawings", pack(ROOT, ROOT / "GF11.zip"))
