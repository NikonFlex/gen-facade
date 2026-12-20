"""Render one validated response in the private folder, outside the shared gallery."""

import json
from pathlib import Path

from playwright.sync_api import sync_playwright

PRIVATE = Path("tmp/hybrid/fresh/d36/private").resolve()
STYLE = """
@page{size:270mm 302mm;margin:0}
*{box-sizing:border-box}
body{margin:0;font:17px/1.4 Arial,sans-serif;color:#20352f}
section{height:301mm;padding:12mm;background:#f8f8f2;break-after:page}
header{display:flex;justify-content:space-between;border-bottom:1px solid #bec9bc;
padding-bottom:12px}
header,b{font:600 15px/1.4 monospace;color:#245948}
h1,h2{font:normal 43px/1.05 Georgia,serif;margin:26px 0 15px;letter-spacing:-.7px}
h2{font-size:26px;margin:12px 0 6px}
aside{background:#e8ede1;padding:16px 21px;border-radius:8px;margin:16px 0}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
td,th{padding:9px;text-align:right;border-bottom:1px solid #c9cfc5}
td:nth-child(-n+2),th:nth-child(-n+2){text-align:left}
article{display:grid;grid-template-columns:197px 1fr 1fr;gap:14px;align-items:center;
padding:20px 0;border-bottom:1px solid #c9cfc5;height:326px}
img{width:100%;display:block;aspect-ratio:1.5}
figure{margin:0;border:3px solid transparent;border-radius:8px;overflow:hidden}
figcaption{padding:6px 10px;font-size:16px}
.won{border-color:#205445;background:#205445;color:white}
.won figcaption:after{content:"Выбор";float:right;font-weight:bold}
small{font-size:15px;color:#52665e}p{margin:8px 0 16px}
"""


def header(n):
    return f"<header><b>GENFACADE　 /　 D36　 /　 ОДИН СЕАНС</b><b>0{n} / 05</b></header>"


def cover(data):
    stats = data["stats"]
    body = "".join(
        "<tr>"
        + "".join(f"<td>{r[k]}</td>" for k in ("factor", "label", "shown", "decided", "won"))
        + "</tr>"
        for r in data["counts"]
    )
    return f"""<section>{header(1)}<h1>Какие решения выбрал участник</h1>
    <p>Роль по анкете — {data["role"]}. Шесть домов, 12 сравнений.
    Слева выбрано {stats["a"]}, справа {stats["b"]}. В {stats["singleView"]} парах
    зарегистрирован только один ракурс.</p>
    <table><tr><th>Задача</th><th>Вариант</th><th>Показов</th><th>С выбором стороны</th>
    <th>Выбран</th></tr>{body}</table>
    <aside>Каждая пара даёт два показа. В столбец «С выбором стороны» входят только пары,
    где участник предпочёл А или Б. Число показов у вариантов разное. Сравнения одного ряда
    и всего дома считаются отдельно.</aside>
    <p>На следующих страницах сохранены порядок, левая и правая стороны, оформление и первый
    открытый ракурс каждой пары. Подписи и зелёная рамка добавлены после ответа.
    Время на экране не доказывает, что участник всё время рассматривал фасад.</p>
    <strong>Это ответы одного человека. Они дают гипотезы для следующего опыта.
    </strong></section>"""


def render_pair(i, record):
    images = ""
    for letter, image in zip("АБ", record["images"], strict=True):
        style = "won" if image["won"] else ""
        images += f"""<figure class="{style}"><img src="../gallery/views/{image["file"]}">
        <figcaption>{letter}　{image["label"]}</figcaption></figure>"""
    return f"""<article><div><b>{i:02}　 /　 {record["factor"]}</b><h2>{record["home"]}</h2>
    <small>{record["view"]}<br>{record["mode"]} · {record["seconds"]} с</small>
    <p>Ответ — {record["answer"]}</p></div>{images}</article>"""


def main():
    data = json.loads((PRIVATE / "session.json").read_text())
    content = cover(data)
    for i in range(0, 12, 3):
        part = "".join(render_pair(j + 1, data["pages"][j]) for j in range(i, i + 3))
        content += f"<section>{header(2 + i // 3)}{part}</section>"
    file = PRIVATE / "review.html"
    file.write_text(f'<!doctype html><meta charset="utf-8"><style>{STYLE}</style>' + content)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(offline=True)
        page.goto(file.as_uri())
        page.evaluate("Promise.all(Array.from(document.images, i=>i.decode()))")
        if page.locator("img").count() != 24:
            raise ValueError("Неполная анкета")
        page.pdf(path=PRIVATE / "D36-session.pdf", print_background=True, prefer_css_page_size=True)
        browser.close()


if __name__ == "__main__":
    main()
