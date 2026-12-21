"""Assemble the research generator locally or run a deterministic batch."""

import argparse
import base64
import json
import subprocess
from pathlib import Path

from tools.hybrid.fresh import d39, d40

SRC = d39.SRC / "synth"
OUT = d39.ROOT / "synthetic"


def catalog(path):
    lib = json.loads(path.read_text())
    kinds, styles = d39.catalog()
    kinds.update(d40.patterns())
    lib["materials"] = kinds
    lib["themes"] = [t for s in styles.values() for t in s["theme"]]
    return lib


def integrated_catalog(lib, houses):
    series = json.loads(houses.read_text())
    fields = ("id", "style", "label", "input", "locked", "reason")
    cards = [{k: c[k] for k in fields} for c in series["cards"]]
    if not series.get("comparison") or len(cards) != 480 or len({c["id"] for c in cards}) != 480:
        raise ValueError("Expected the final 480 cards from build23.mjs")
    return {**lib, "houses": cards}


def module_files(*, yard, studio25):
    files = {
        "gf-composition": "composition.mjs",
        "gf-rooms": "rooms.mjs",
        "gf-wings": "wings.mjs",
        "gf-storeys26": "storeys26.mjs",
        "gf-colour": "colour.mjs",
        "gf-balance": "balance.mjs",
        "gf-restyle": "restyle.mjs",
        "gf-shortlist": "shortlist.mjs",
        "gf-proportions": "proportions.mjs",
        "gf-activity": "activity.mjs",
        "gf-finishes": "finishes.mjs",
        "gf-sightlines": "sightlines.mjs",
        "gf-daylight": "daylight.mjs",
        "gf-spacing": "spacing.mjs",
        "gf-boundaries": "boundaries.mjs",
        "gf-recesses": "recesses.mjs",
        "gf-neighbours": "neighbours.mjs",
        "gf-wing-links": "wing-links.mjs",
        "gf-ridge-lock": "ridge-lock.mjs",
        "gf-pediment": "pediment.mjs",
        "gf-projection": "projection.mjs",
        "gf-screens": "screens.mjs",
        "gf-views": "views.mjs",
        "gf-operable": "operable.mjs",
        "gf-orientation": "orientation.mjs",
        "gf-streetRooms": "streetRooms.mjs",
        "gf-veranda": "veranda.mjs",
        "gf-decks": "decks.mjs",
        "gf-details": "details.mjs",
        "gf-casing": "casing.mjs",
        "gf-linework": "linework.mjs",
        "gf-strokes": "strokes.mjs",
        "gf-roofview": "roofview.mjs",
        "gf-roofForms": "roofForms.mjs",
        "gf-roof27": "roof27.mjs",
        "gf-study27": "study27.mjs",
        "gf-approach": "approach.mjs",
        "gf-shade": "shade.mjs",
        "gf-rules": "rules.mjs",
        "gf-openings": "openings.mjs",
        "gf-openings28": "openings28.mjs",
        "three": "three.module.js",
        "texture": "TextureUtils.js",
        "exporter": "GLTFExporter.js",
    }
    if studio25:
        for name in (
            "project25", "core", "compat28", "variants210", "controls30", "samples30",
            "panel31", "looks31", "proposals31", "check31", "outlets31", "rank31", "search31",
        ):
            files[f"gf-{name}"] = f"{name}.mjs"
    if yard or studio25:
        for name in (
            "yard",
            "yardGarden",
            "yardGeometry",
            "yardObjects",
            "yardRoute",
            "yardTerrain",
            "yardGrading",
            "yardRays",
            "yardChoice",
            "project24",
            "garden24",
        ):
            files[f"gf-{name}"] = f"{name}.mjs"
    for module in sorted(SRC.glob("*21.mjs")):
        if module.stem not in {"audit21", "gallery21"}:
            files[f"gf-{module.stem}"] = module.name
    return files


def assemble(lib, three, *, yard=False, studio25=False):
    if studio25:
        samples = SRC.parents[3] / "tests" / "fixtures" / "gf29"
        context = {
            file.stem: json.loads(file.read_text()) for file in sorted(samples.glob("*.json"))
        }
        details = json.loads((samples.parents[1] / "functional28.json").read_text())
        support = json.loads((samples.parent / "roof27.project.json").read_text())
        lib = {**lib, "context29": context, "functional28": details, "support27": support}
    files = module_files(yard=yard, studio25=studio25)
    modules = {}
    for key, name in files.items():
        source = ((SRC if name.endswith(".mjs") else three) / name).read_text()
        for other, file in files.items():
            source = source.replace(f"'./{file}'", f"'{other}'")
        modules[key] = "data:text/javascript;base64," + base64.b64encode(source.encode()).decode()
    license_text = (three / "three-license.txt").read_text()
    ui = "yardUI.mjs" if yard else "ui.mjs"
    scripts = ["core.mjs", "scene.mjs"]
    if yard or studio25:
        scripts.append("yardScene.mjs")
    if studio25:
        scripts.append("studio25.mjs")
    script = "\n".join((SRC / name).read_text() for name in [*scripts, ui])
    for key, name in files.items():
        script = script.replace(f"'./{name}'", f"'{key}'")
    page = (SRC / ("yard.html" if yard else "studio.html")).read_text()
    if studio25:
        page = page.replace("<header>", (SRC / "studio25.html").read_text() + "<header>")
    if yard or studio25:
        page = page.replace("<!--EVIDENCE-->", (SRC / "yardEvidence.html").read_text())
    page = page.replace("/*SCRIPT*/", script).replace("/*MODULES*/", json.dumps(modules))
    data = json.dumps(lib, ensure_ascii=False).replace("<", "\\u003c")
    return page.replace("/*LIB*/", data) + "\n<!--" + license_text + "-->"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=SRC / "library.json")
    parser.add_argument("--three", type=Path, default=d39.ROOT / "handout/volumes")
    parser.add_argument("--studio-dir", type=Path, default=OUT)
    parser.add_argument("--studio25", action="store_true", help="Unified editor with --houses")
    parser.add_argument("--yard", action="store_true", help="Build the 70-scene landscape gallery")
    parser.add_argument("--houses", type=Path, help="Final houses.json for the integrated yard")
    parser.add_argument("--batch", type=Path)
    parser.add_argument("--settings", type=Path)
    parser.add_argument("--count", type=int, default=1)
    parser.add_argument("--mix", action="store_true")
    parser.add_argument("--holdout", action="store_true", help="Only the held-out family in --mix")
    args = parser.parse_args()
    if args.studio25 and (not args.houses or args.yard or args.batch):
        parser.error("--studio25 requires --houses without --yard or --batch")
    if args.houses and not args.studio25 and (not args.yard or args.batch):
        parser.error("--houses requires --yard without --batch")
    if args.holdout and not args.mix:
        parser.error("--holdout requires --mix")
    if args.mix and (args.settings or not args.batch):
        parser.error("--mix requires --batch and generates its own settings")
    if not 1 <= args.count <= 10000 or (not args.batch and (args.settings or args.count != 1)):
        parser.error("Use --batch PATH with --count 1..10000 or --settings")
    lib = catalog(args.config)
    if args.batch:
        run_batch(lib, args)
    else:
        args.studio_dir.mkdir(parents=True, exist_ok=True)
        page = args.studio_dir / "index.html"
        (args.studio_dir / "catalog.json").write_text(json.dumps(lib))
        if args.houses:
            lib = integrated_catalog(lib, args.houses)
        page.write_text(assemble(lib, args.three, yard=args.yard, studio25=args.studio25))
        print(page)


def run_batch(lib, args):
    import tempfile

    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / "catalog.json"
        path.write_text(json.dumps(lib))
        cmd = ["node", str(SRC / "batch.mjs"), str(path), str(args.batch)]
        mode = "holdout" if args.holdout else "mix" if args.mix else "layout"
        cmd.extend([str(args.settings or ""), str(args.count), mode])
        subprocess.run(cmd, check=True)  # noqa: S603 - fixed local module, no shell
    print(args.batch)


if __name__ == "__main__":
    main()
