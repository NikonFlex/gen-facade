"""Сборка исследовательского каталога D39а из конфигурации и шести архивов CC0."""

import base64
import hashlib
import json
import shutil
import tomllib
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

from genfacade import config, schema
from genfacade.render import hatch

ROOT = Path("tmp/hybrid/fresh")
CACHE = ROOT / "d39"
OUT = CACHE / "web"
SRC = Path(__file__).parent
DOC = Path("docs/hybrid")
ASSETS = ["Bricks105", "Plaster001", "Concrete045", "Planks037A", "Rock030", "RoofingTiles001"]
GROUPS = """RoofKind DormerRoof PorchKind StairsSide ColumnStyle RailingStyle DeckMaterial
WindowGrid SillShape CasingShape ShutterShape CanopyShape DoorShape WallDecorKind""".split()


def catalog():
    lib = config.load().library
    kinds = {}
    for key, color in lib.kinds.items():
        tile = lib.patterns.get(key)
        grain = lib.grain[key]
        kinds[key] = dict(
            color=color,
            grain=grain,
            model=lib.model_kinds.get(key, key),
            rough=lib.surface[grain].roughness,
            svg="",
            size=None,
        )
        if tile:
            drawing = hatch.pattern(key, tile, color, lib.pattern_darken)
            kinds[key].update(
                svg=ElementTree.tostring(drawing, encoding="unicode"), size=hatch.tile_m(tile)
            )
    styles = tomllib.loads(Path("genfacade/config/styles.toml").read_text())["styles"]
    fields = "palette theme column_style railing_style deck_material porch_roof_kind".split()
    return kinds, {key: {k: s[k] for k in fields} for key, s in styles.items()}


def retrieve(name, out):
    file = CACHE / f"{name}.zip"
    url = f"https://ambientcg.com/get?file={name}_1K-JPG.zip"
    if not file.exists():
        part = file.with_suffix(".part")
        import requests

        response = requests.get(url, timeout=120)
        response.raise_for_status()
        part.write_bytes(response.content)
        part.replace(file)
    with ZipFile(file) as z:
        for channel in ["Color", "NormalGL", "Roughness"]:
            image = z.read(f"{name}_1K-JPG_{channel}.jpg")
            if not image.startswith(b"\xff\xd8"):
                raise ValueError(name)
            (out / f"{name}-{channel}.jpg").write_bytes(image)
    return [name, url, "CC0-1.0", hashlib.sha256(file.read_bytes()).hexdigest()]


def table(name, rows):
    text = "".join("\t".join(map(str, row)) + "\n" for row in rows)
    (DOC / f"d39-{name}.tsv").write_text(text)


def run(extra=None):
    target = ROOT / "d40" if extra else CACHE
    out = target / "web"
    version = "D40" if extra else "D39"
    out.mkdir(exist_ok=True, parents=True)
    kinds, styles = catalog()
    groups = {g: [x.value for x in getattr(schema, g)] for g in GROUPS}
    table(
        "elements",
        [["schema", "n", "values"], *[[g, len(v), ",".join(v)] for g, v in groups.items()]],
    )
    table(
        "materials",
        [
            ["kind", "model", "grain", "color", "period_m", "styles"],
            *[
                [
                    k,
                    m["model"],
                    m["grain"],
                    m["color"],
                    m["size"] or "-",
                    ",".join(
                        s for s, v in styles.items() if any(k in a for a in v["palette"].values())
                    )
                    or "-",
                ]
                for k, m in kinds.items()
            ],
        ],
    )
    table(
        "assets",
        [["name", "url", "license", "archive_sha256"], *[retrieve(n, out) for n in ASSETS]],
    )
    if extra:
        kinds.update(extra)
    data = json.dumps(
        dict(version=version, kinds=kinds, styles=styles, groups=groups, assets=ASSETS),
        ensure_ascii=False,
    )
    page = (SRC / "d39.html").read_text().replace("/*DATA*/", data)
    for name in ("three.module.js", "three-license.txt"):
        shutil.copyfile(ROOT / "handout/volumes" / name, out / name)
    script = (SRC / "d39.mjs").read_text()
    script = script.replace("/*UV*/", (SRC / "d40_uv.mjs").read_text())
    page = page.replace("/*VERSION*/", version).replace("/*COUNT*/", str(len(kinds)))
    (out / "index.html").write_text(page.replace("/*SCRIPT*/", script))
    # Standalone file for local viewing without a server.
    images = {
        p.name: "data:image/jpeg;base64," + base64.b64encode(p.read_bytes()).decode()
        for p in sorted(out.glob("*.jpg"))
    }
    module = base64.b64encode((out / "three.module.js").read_bytes()).decode()
    script = script.replace("./three.module.js", "data:text/javascript;base64," + module)
    script = script.replace("/*FILES*/{}", json.dumps(images))
    page = page.replace("/*SCRIPT*/", script)
    (target / f"{version}.html").write_text(
        page + "\n<!--" + (out / "three-license.txt").read_text() + "-->"
    )


if __name__ == "__main__":
    run()
