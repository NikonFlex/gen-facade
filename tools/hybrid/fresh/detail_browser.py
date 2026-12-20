"""Verify dimensions and placement of exported window parts in the local offline studio."""

import json
import math
import struct
from pathlib import Path

from playwright.sync_api import sync_playwright


def require(ok, name):
    if not ok:
        raise ValueError(name)


def download(page, key):
    with page.expect_download() as job:
        page.click("#" + key)
    return job.value.path().read_bytes()


def centre(wall, part):
    x, y = wall["start"]
    dx, dy = [(v - u) / wall["length"] for u, v in zip(wall["start"], wall["end"], strict=True)]
    u = part["x"] + part["width"] / 2
    v = part["depth"] / 2
    return (x + dx * u + dy * v, part["y"] + part["height"] / 2, -y - dy * u + dx * v)


def check_node(model, node, wall, part):
    require(node["name"] == f"window-{wall['index']}-{part['layer']}", part["layer"])
    prim = model["meshes"][node["mesh"]]["primitives"][0]
    acc = model["accessors"][prim["attributes"]["POSITION"]]
    for lo, hi, key in zip(acc["min"], acc["max"], ("width", "height", "depth"), strict=True):
        require(abs(hi - lo - part[key]) < 1e-6, key)
    pos = node["matrix"][12:15] if "matrix" in node else node["translation"]
    require(math.dist(pos, centre(wall, part)) < 1e-6, "centre")


def check_export(page):
    h = json.loads(download(page, "json"))
    glb = download(page, "glb")
    require(glb[:4] == b"glTF", "glTF")
    length = struct.unpack_from("<I", glb, 12)[0]
    model = json.loads(glb[20 : 20 + length])
    nodes = [n for n in model["nodes"] if n.get("name", "").startswith("window-")]
    parts = [
        (h["walls"][w["wall"]], p)
        for w in h["metrics"]["details"]
        for item in w["items"]
        for p in item["parts"]
    ]
    require(nodes, "empty export")
    for node, (wall, part) in zip(nodes, parts, strict=True):
        check_node(model, node, wall, part)
    print(h["c"]["plan"], len(nodes))
    return h


def run(browser):
    page = browser.new_page(offline=True, viewport={"width": 1310, "height": 920})
    page.set_default_timeout(60000)
    errors = []

    def capture(error):
        errors.append(str(error))

    page.on("pageerror", capture)
    page.goto(Path("tmp/hybrid/fresh/synthetic/index.html").resolve().as_uri() + "#details")
    page.wait_for_selector("#detailStats:not(:empty)")
    h = check_export(page)
    page.check("#lock")
    page.wait_for_selector("#json:enabled")
    page.select_option("#grid", "clear")
    page.wait_for_selector("#json:enabled")
    clear = json.loads(download(page, "json"))
    require(h["walls"] == clear["walls"], "fixed")
    require(h["metrics"]["glassArea"] < clear["metrics"]["glassArea"], "glass")
    page.uncheck("#lock")
    page.click("#reset")
    page.wait_for_selector("#json:enabled")
    page.select_option("#casing", "board")
    page.wait_for_selector("#json:enabled")
    check_export(page)
    page.set_viewport_size({"width": 390, "height": 844})
    require(page.evaluate("document.body.scrollWidth <= 390"), "width")
    require(not errors, errors)


if __name__ == "__main__":
    with sync_playwright() as pw:
        run(pw.chromium.launch(args=["--enable-unsafe-swiftshader"]))
