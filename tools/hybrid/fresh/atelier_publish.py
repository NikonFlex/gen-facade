"""Локальная раздача D28–33. Нужны запущенный HTTP-сервер, Chromium и pandoc."""

import base64
import subprocess
import zipfile
from pathlib import Path

from playwright.sync_api import sync_playwright

DEST = Path("tmp/hybrid/fresh/handout/atelier")
DOC = Path("docs/hybrid")
URL = "http://127.0.0.1:18787/atelier/"
STYLE = """
*{box-sizing:border-box}
body{max-width:1000px;margin:auto;padding:3vw 5vw;background:#f7f5ef;
color:#183733;font:17px/1.53 system-ui}
a,strong{color:#006956}
h1{font:normal clamp(36px,5vw,60px)/1.1 Georgia}

h2{font-size:26px;line-height:1.2;padding-top:1em;border-top:2px solid #006956;margin-top:1.8em}

section{display:grid;grid-template-columns:repeat(2,1fr);gap:10px}

img{display:block;width:100%;margin-bottom:6px;border-radius:6px}

nav{display:flex;flex-wrap:wrap;gap:14px}
nav a{padding:10px 15px;background:#dcece3;border-radius:8px}

div{overflow:auto}
table{border-collapse:collapse;font:15px/1.4 system-ui}
td,th{padding:10px;border-bottom:1px solid #ccc}

th{background:#183733;color:white}
tr:nth-child(even){background:#e2eee8}

@page{size:A4;margin:16mm}

@media print{body{padding:0;background:white;font:10pt/1.42 'DejaVu Sans'}
nav{display:none}

h1{font-size:25pt}
h2{break-before:page;font-size:16pt;margin:0;padding-top:10px}

h2:first-of-type{break-before:auto}
section{font-size:8pt}
div{overflow:visible}

table{font:9pt/1.26 'DejaVu Sans'}
td,th{padding:6px}
*{print-color-adjust:exact}
a{text-decoration:none}
}

"""


def require(condition):
    if not condition:
        raise ValueError("Не прошла проверка галереи")


def report():
    md = (DOC / "atelier.md").read_text()
    md = md[md.index("## С чего") : md.index("## Повтор")].replace("[проверено] ", "")
    figures = "".join(
        f'<a href="./#02-{i + 1}"><img src="thumb{i}.jpg" alt="{s}">{s}</a>'
        for i, s in enumerate(
            ["Северная доска", "Кирпичная усадьба", "Дом прерий", "Светлый модернизм"]
        )
    )
    body = subprocess.check_output(
        ["/usr/bin/pandoc", "-f", "gfm", "-t", "html"], input=md.encode()
    ).decode()
    body = body.replace("<!-- homes -->", "<section>" + figures + "</section>")
    body = body.replace("<table>", "<div><table>").replace("</table>", "</table></div>")
    return f"""<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>320 домов · сравнение методов</title><style>{STYLE}</style>
<nav><a href="./">Галерея 3D</a><a href="study.pdf">PDF</a>
<a href="houses.zip">Все 320 GLB</a><a href="tables.zip">Код и таблицы</a></nav>
<h1>320 домов по четырём наборам правил</h1>{body}</html>"""


def render(page):
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.goto(URL + "#02-1")
    page.wait_for_function('document.querySelector("#name").textContent.length>2')
    for i in range(4):
        page.locator("#styles button").nth(i).click()
        data = page.evaluate('document.querySelector("canvas").toDataURL("image/jpeg",.92)')
        (DEST / f"thumb{i}.jpg").write_bytes(base64.b64decode(data.split(",")[1]))
    page.locator("#styles button").first.click()
    require(page.locator("#topics button").count() == 6)
    page.locator("#topics button").last.click()
    require(page.locator("#source").get_attribute("href") == "../library.html#34")
    page.locator("#pair").click()
    require(page.locator("#ideas").is_hidden() and page.locator("#checks").is_hidden())
    require(page.locator("#styles").is_hidden())
    for select in page.locator("#vote select").all():
        select.select_option("skip")
    page.locator("#vote button").click()
    require(page.evaluate("localStorage.length") == 0)
    page.locator("#switch button").last.click()
    page.locator("#vote button").click()
    require(page.evaluate("JSON.parse(localStorage['atelier-1']).length") == 1)
    page.locator("#pair").click()
    page.set_viewport_size({"width": 390, "height": 880})
    page.locator("#number").select_option("79")
    page.locator("#neutral").click()
    for i in [2, 3, 5, 0]:
        page.locator("#cameras button").nth(i).click()
    require(page.evaluate("document.documentElement.scrollWidth") == 390)
    require(page.locator("#download").get_attribute("href").startswith("glb/80-"))
    (DEST / "study.html").write_text(report())
    page.goto(URL + "study.html")
    require(page.locator("img").count() == 4)
    require(not errors)
    page.pdf(path=str(DEST / "study.pdf"), prefer_css_page_size=True, print_background=True)


def offline():
    # file:// blocks fetch and module imports. Bundle the same viewer for local use.
    def source(name):
        return (DEST / name).read_text()

    def module(name):
        return (
            source(name)
            .split("from './three.module.js';", 1)[-1]
            .replace("export function ", "function ")
        )

    three = base64.b64encode((DEST / "three.module.js").read_bytes()).decode()
    script = f"import * as T from 'data:text/javascript;base64,{three}';\n"
    script += module("atelier_mesh.mjs") + "\n" + module("atelier_rules.mjs") + "\n"
    ui = source("atelier_ui.mjs")
    script += "\n".join(line for line in ui.splitlines() if not line.startswith("import "))
    script = script.replace("await (await fetch('./homes.json')).json()", source("homes.json"))
    html = source("index.html").replace('src="atelier_ui.mjs">', ">" + script)
    (DEST / "offline.html").write_text(html)
    with zipfile.ZipFile(DEST / "offline.zip", "w", zipfile.ZIP_DEFLATED) as z:
        z.write(DEST.parent / "library.html", "library.html")
        for path in [
            *DEST.glob("glb/*.glb"),
            *DEST.glob("thumb*.jpg"),
            *(
                DEST / name
                for name in (
                    "offline.html",
                    "study.html",
                    "study.pdf",
                    "three-license.txt",
                    "homes.json",
                    "atelier-rules.tsv",
                    "atelier-rules.xlsx",
                )
            ),
        ]:
            z.write(path, path.relative_to(DEST.parent))


def archives():
    files = list(DEST.glob("glb/*.glb"))
    require(len(files) == 320)
    with zipfile.ZipFile(DEST / "houses.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(files) + [DEST / "homes.json", DEST / "study.pdf"]:
            z.write(f, f.relative_to(DEST))
    with zipfile.ZipFile(DEST / "tables.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for f in [
            *DOC.glob("atelier*"),
            *Path("tools/hybrid/fresh").glob("atelier*"),
            Path("tests/test_fresh_atelier.py"),
        ]:
            z.write(f)
        z.write(DEST / "study.pdf", "study.pdf")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--enable-unsafe-swiftshader"])
        render(browser.new_page(viewport={"width": 1340, "height": 940}))
        browser.close()
    archives()
    offline()
