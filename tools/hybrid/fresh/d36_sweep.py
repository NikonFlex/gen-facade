"""Render controlled pairs with the gallery renderer, without a network connection."""

import argparse
import base64
import csv
import json
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path("tmp/hybrid/fresh/d36").resolve()
SRC = Path(__file__).parent.resolve()
THREE = ROOT.parent / "handout/volumes/three.module.js"
COLUMNS = "home white width height kind az el a b px8 px24 px48".split()


def bundle(entry, modules=()):
    files = ["volumes", "volume_mesh", "d36", "d36_camera", "d36_rows", *modules]
    imports = {}
    for path in [THREE, *(SRC / (name + ".mjs") for name in files)]:
        script = path.read_text().replace("from './", "from '")
        imports[path.name] = (
            "data:text/javascript;base64," + base64.b64encode(script.encode()).decode()
        )
    source = (SRC / entry).read_text().replace("from './", "from '")
    mapping = json.dumps({"imports": imports})
    return f'<script type="importmap">{mapping}</script><script type="module">{source}</script>'


def write_run(page, folder, args, case):
    home, white, batch, angles = case
    suffix = f"{home}-{int(white)}-{batch}"
    path = folder / f"{suffix}.tsv"
    if path.exists() and not args.replace:
        return
    start = time.monotonic()
    size = [args.width, args.width * 2 // 3]
    payload = [[home, white, *size, args.rows], angles, args.standard]
    data = page.evaluate("a=>window.sample(...a)", payload)
    for name, encoded in data["images"].items():
        (folder / f"{name}.webp").write_bytes(base64.b64decode(encoded))
    with path.with_suffix(".tmp").open("w") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(COLUMNS)
        writer.writerows(data["rows"])
    path.with_suffix(".tmp").replace(path)
    print(
        suffix,
        len(angles) * (3 if args.rows else 8),
        "frames",
        round(time.monotonic() - start, 2),
        "s",
        flush=True,
    )


def cases(args):
    if args.clear:
        if not (args.rows and args.standard and 6 not in args.homes):
            raise ValueError("Для чистого вида нужны ряды 1–5")
        angles = [["standard", 7, 0]]
    elif args.standard:
        angles = [["standard", i, 0] for i in range(7)]
    else:
        angles = [["orbit", a, e] for e in args.elevations for a in range(0, 360, args.step)]
        # Complete a balanced coarse grid before filling in intermediate views.
        angles = angles[::2] + angles[1::2]
    for i in range(0, len(angles), args.batch):
        for home in args.homes:
            for white in [False, True]:
                yield home, white, i, angles[i : i + args.batch]


def main(args):
    folder = ROOT / args.run
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / "test.html"
    file.write_text('<meta charset="utf-8">' + bundle("d36_sweep.mjs"))
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--enable-unsafe-swiftshader"])
        page = browser.new_page(offline=True)
        page.on("pageerror", lambda error: print(error, flush=True))
        page.goto(file.as_uri())
        page.wait_for_function("typeof window.sample==='function'", timeout=10000)
        for case in cases(args):
            write_run(page, folder, args, case)
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run")
    parser.add_argument("--clear", action="store_true")
    parser.add_argument("--rows", action="store_true")
    parser.add_argument("--standard", action="store_true")
    parser.add_argument("--width", type=int, default=960)
    parser.add_argument("--batch", type=int, default=6)
    parser.add_argument("--step", type=int, default=15)
    parser.add_argument("--homes", nargs="+", type=int, default=list(range(1, 7)))
    parser.add_argument("--elevations", nargs="+", type=int, default=[0, 15, 30])
    parser.add_argument("--replace", action="store_true")
    main(parser.parse_args())
