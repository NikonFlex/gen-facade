"""Render D35 from the actual viewer and validate offline navigation."""

import base64
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from playwright.sync_api import sync_playwright

DEST = Path("tmp/hybrid/fresh/handout/volumes").resolve()
URL = "http://127.0.0.1:18787/volumes/"


def check(ok):
    if not ok:
        raise ValueError("Нарушена сборка альбома D35")


def data(path):
    return base64.b64encode((DEST / path).read_bytes()).decode()


def offline():
    def code(path):
        lines = (DEST / path).read_text().splitlines()
        return "\n".join(s.removeprefix("export ") for s in lines if not s.startswith("import "))

    script = f"import * as T from 'data:text/javascript;base64,{data('three.module.js')}';\n"
    script += "\n".join(code(f) for f in ["volumes.mjs", "volume_mesh.mjs", "volume_ui.mjs"])
    html = (DEST / "index.html").read_text().replace('src="volume_ui.mjs">', ">" + script)
    (DEST / "offline.html").write_text(html)
    with ZipFile(DEST / "houses.zip", "w", ZIP_DEFLATED) as z:
        z.write(DEST.parent / "library.html", "library.html")
        for path in ["album.pdf", "three-license.txt", "offline.html"]:
            z.write(DEST / path, "volumes/" + path)
        for i in range(1, 7):
            for path in [f"{i}.jpg", f"glb/{i}.glb"]:
                z.write(DEST / path, "volumes/" + path)


def snap(page, name):
    jpg = page.evaluate('document.querySelector("canvas").toDataURL("image/jpeg",.94)')
    raw = base64.b64decode(jpg.split(",")[1])
    check(len(raw) > 16000)
    (DEST / name).write_bytes(raw)


def spread(i, title, tag, idea, cards):
    return f"""<section>
    <div class="top">ПЛАН И ОБЪЁМ　 /　 0{i}　 ·　 {tag}</div>
    <h1>{title}</h1>
    <main><img src="{i}.jpg"><aside><img src="rear{i}.jpg"><img src="top{i}.jpg"></aside></main>
    <p>{idea}</p>
    <div class="cards">{cards}</div>
    <footer>Исследовательский эскиз　 /　 Авторские размеры. Без расчёта конструкций</footer>
    </section>"""


def render(browser):
    page = browser.new_page(viewport={"width": 1170, "height": 1060}, device_scale_factor=1.6)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(URL)
    page.wait_for_selector("#views button")
    pages = []
    covers = []
    for i in range(1, 7):
        page.locator("#list button").nth(i - 1).click()
        title = page.inner_text("#name")
        check(page.locator("#download").get_attribute("href") == f"glb/{i}.glb")
        snap(page, f"{i}.jpg")
        views = page.locator("#views button")
        views.nth(3).click()
        snap(page, f"rear{i}.jpg")
        views.nth(5).click()
        snap(page, f"top{i}.jpg")
        page.locator("#levels button").last.click()
        check(page.locator("#plan polygon").count() >= 2)
        cards = page.locator("#read").inner_html().replace('href="../library.html#', 'href="#')
        cards = cards.replace("<a ", "<b ").replace("</a>", "</b>").replace(" ↗", "")
        pages.append(
            spread(
                i,
                title,
                page.inner_text("#tag").split("/", 1)[-1].strip(),
                page.inner_text("#idea"),
                cards,
            )
        )
        covers.append(f'<div><img src="{i}.jpg">0{i}　{title}</div>')
    check(not errors)
    css = """
    @page{size:A4 landscape;margin:0} *{box-sizing:border-box}
    body{margin:0;color:#153932;font:10pt/1.35 'DejaVu Sans'}
    section{position:relative;width:297mm;height:209mm;padding:10mm 14mm;break-after:page}
    section:last-child{break-after:auto}
    h1{font:24pt 'DejaVu Serif';margin:2mm 0 4mm}
    .top,footer{font-size:8pt;letter-spacing:.4pt;color:#56665b}
    main{display:grid;grid-template-columns:2fr 1fr;height:92mm;gap:3mm}
    main img{height:92mm;object-fit:contain}aside img{height:45mm}
    aside{display:grid;gap:2mm}
    img{display:block;width:100%;border-radius:1.6mm}
    .cards{display:grid;grid-template-columns:1fr 1fr;gap:3mm 6mm}
    article{border-top:.25mm solid #96a39d;padding-top:1.8mm;font-size:9pt}
    article p{margin:1mm 0}article b{color:#87452b}
    footer{position:absolute;bottom:6mm}
    .all{display:grid;grid-template-columns:repeat(3,1fr);gap:7mm 4mm}
    .all img{margin-bottom:2mm}.all div{font-weight:bold}
    """
    doc = f"""<!doctype html><meta charset="utf-8"><style>{css}</style>
    <section><div class="top">АРХИТЕКТУРНАЯ СЕРИЯ　 /　 02</div>
    <h1>Шесть домов с разными планами</h1>
    <p>Проверяем, как двор, перепад пола и форма крыши меняют положение проёмов.</p>
    <div class="all">{"".join(covers)}</div>
    <footer>Далее — три ракурса каждого дома. Номера ведут к вопросам картотеки.</footer>
    </section>{"".join(pages)}"""
    page.close()
    page = browser.new_page()
    page.set_content(f'<base href="{URL}">' + doc)
    page.pdf(path=str(DEST / "album.pdf"), prefer_css_page_size=True, print_background=True)
    page.close()


def verify(browser):
    page = browser.new_page(viewport={"width": 390, "height": 884}, offline=True)
    page.goto((DEST / "offline.html").as_uri() + "#3")
    page.wait_for_selector("#views button")
    check(page.inner_text("#name") == "Два горизонта")
    page.locator("#levels button").last.click()
    check(page.locator('#plan polygon[fill="none"]').count() == 1)
    page.locator("#list button").nth(4).click()
    page.locator("#levels button").last.click()
    check(page.locator('#plan polygon[fill="none"]').count() == 2)
    check(page.evaluate("document.documentElement.scrollWidth") == 390)
    page.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--enable-unsafe-swiftshader"])
        render(browser)
        offline()
        verify(browser)
        browser.close()
