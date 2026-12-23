"""Publish both static galleries behind the existing 8861 document root."""

from pathlib import Path


def publish(outputs):
    old = outputs / "gf861"
    current = old / "public"
    base = old / "gallery"
    new = outputs / "gf861-v2"
    target = new / "site"
    if current.exists() and (
        not current.is_symlink() or current.resolve() not in (base.resolve(), target.resolve())
    ):
        raise ValueError("Unexpected document root")
    for folder in (base, new / "gallery"):
        if not (folder / "GF861.zip").is_file() or not (folder / "index.html").is_file():
            raise ValueError("Missing gallery")
    if target.exists() and not (target / ".gf861-site").is_file():
        raise ValueError("Not a gf861 site")
    target.mkdir(exist_ok=True)
    (target / ".gf861-site").touch()
    for entry in [*base.iterdir(), new / "gallery"]:
        if entry.is_symlink():
            raise ValueError("Unexpected symlink")
        name = "v2" if entry.parent == new else entry.name
        if name == "index.html" or name.startswith("."):
            continue
        link = target / name
        if link.is_symlink() and link.resolve() == entry.resolve():
            continue
        link.symlink_to(entry.resolve())
    page = (base / "index.html").read_text()
    key = '<a id="download-zip"'
    if page.count(key) != 1:
        raise ValueError("Unexpected template")
    button = '<a class="btn btn-primary btn-sm link" href="v2/">v0.2 · Открытый агент →</a>'
    temp = target / "index.part"
    temp.write_text(page.replace(key, button + key))
    temp.replace(target / "index.html")
    pending = old / "gf861-v2.next"
    pending.symlink_to(target.resolve())
    pending.replace(current)


if __name__ == "__main__":
    publish(Path("outputs"))
