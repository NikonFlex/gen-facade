"""Render the 3D cards of a new local gallery build using the assembled studio."""

import base64
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

PRESERVE = """
const get=HTMLCanvasElement.prototype.getContext;
HTMLCanvasElement.prototype.getContext=function(t,o){
 return get.call(this,t,t.startsWith('webgl')?{...o,preserveDrawingBuffer:true}:o);
};
"""


def open_project(page, root, row):
    fragment = row["href"].removeprefix("../")
    if page.url == "about:blank":
        page.goto((root / "index.html").as_uri() + fragment)
        page.add_style_tag(content="#stage{width:720px!important;height:540px!important}")
    else:
        page.evaluate(
            "h=>{document.querySelector('#result25').textContent='';location.hash=h}", fragment
        )
    page.wait_for_function("document.querySelector('#result25')?.textContent.length>0")
    result = page.locator("#result25")
    if (
        result.evaluate("e=>e.classList.contains('warning')")
        or row["garden"] not in result.inner_text()
    ):
        raise ValueError(f"{row['id']} · {result.inner_text()}")
    page.wait_for_function("document.querySelector('#stage canvas').width===720")


def render(root):
    folder = root / "gallery"
    projects = json.loads((folder / "projects.json").read_text())
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--enable-unsafe-swiftshader"])
        page = browser.new_page(viewport={"width": 1150, "height": 750})
        page.set_default_timeout(90000)
        page.add_init_script(PRESERVE)
        errors = []
        page.on("pageerror", lambda exc: errors.append(exc))
        for row in projects:
            target = folder / row["image"]
            if target.suffix != ".webp":
                continue
            open_project(page, root, row)
            encoded = page.locator("#stage canvas").evaluate(
                "e=>e.toDataURL('image/webp',.9).split(',')[1]"
            )
            data = base64.b64decode(encoded)
            if errors or len(data) < 5000:
                raise ValueError(f"{row['id']} · check WebGL capture: {errors}")
            target.write_bytes(data)
            print(row["id"], len(data), flush=True)
        browser.close()


if __name__ == "__main__":
    render(Path(sys.argv[1]).resolve())
