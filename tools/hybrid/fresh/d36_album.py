"""A short illustrated reading guide for D36, printed from the same renders."""

import csv
from pathlib import Path

from playwright.sync_api import sync_playwright

from tools.hybrid.fresh.d36_sweep import ROOT

NAMES = [
    "Мастерская у сада",
    "Дом с оливой",
    "Два горизонта",
    "Красный фронтон",
    "Жилой мост",
    "Фонарь",
]
NOTES = [
    ("Четыре окна мастерской", "Длинная стена скрыта от входа. На виде слева мешает крона дерева."),
    ("Три окна за двором", "Из двора этот ряд не виден. Рассмотрите противоположную стену."),
    ("Левое крыло", "Перепад полов 1,5 м. Все отметки ряда измерены от пола нижнего крыла."),
    (
        "Этаж под коньком",
        "Среднее окно остаётся на оси двери. Меняются только отметки"
        " трёх окон ряда.",
    ),
    (
        "Ряд над проходом",
        "Пять окон расположены на одном уровне пола, над двумя раздельными крыльями.",
    ),
    ("Восемь граней", "На каждой грани зала одно окно. Входное крыло имеет отдельный ритм."),
]
STYLE = """
@page {size: 320mm 248mm; margin:0}
*{box-sizing:border-box}body{margin:0;color:#1c342e;font:16px/1.35 Arial,sans-serif}
section{width:320mm;height:247mm;break-after:page;padding:12mm;background:#f8f8f2}
header{border-bottom:1px solid #bec9bc;display:flex;justify-content:space-between;
padding-bottom:10px}
header,b{font:600 14px/1.4 monospace;letter-spacing:1px;color:#245948}
h1,h2{font:normal 43px/1.05 Georgia,serif;margin:20px 0 12px;letter-spacing:-.7px}
h2{font-size:27px;margin:12px 0 5px}
p{margin:0 0 12px} .grid,.two{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}
.two{grid-template-columns:1fr 1fr;gap:26px;margin-top:18px}
figure{margin:0}img{width:100%;display:block;border-radius:6px;aspect-ratio:1.5}
figcaption{margin:5px 0;font-size:15px}
strong{color:#aa4627}aside{background:#e8ede1;padding:16px 21px;border-radius:7px}
aside h2{margin-top:0}aside p:last-child{margin-bottom:0}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
td,th{padding:7px 5px;text-align:right;border-bottom:1px solid #c9cfc5}
td:first-child,th:first-child{text-align:left}
.small img{height:180px;object-fit:cover}
.cover img{height:238px;object-fit:contain}
.cover figcaption{font-size:14px}
"""


def frame(h, key, view, text):
    src = f"gallery/views/{h}-{key}-0-{view}.webp"
    return f'<figure><img src="{src}"><figcaption>{text}</figcaption></figure>'


def header(n):
    return (
        f"<header><b>GENFACADE　 /　 ИССЛЕДОВАНИЕ D36</b><b>20.12.2026　　 {n:02} / 08</b></header>"
    )


def cover():
    pictures = "".join(frame(i, "source", 0, name) for i, name in enumerate(NAMES, 1))
    return f"""<section>{header(1)}<h1>Как сравнивать фасады одного дома</h1>
    <p>Шесть схем, 48 решений для дома целиком и 15 вариантов отдельных рядов окон.</p>
    <div class="grid cover">{pictures}</div>
    <div class="two"><p><strong>Как читать.</strong> На следующих пяти листах сравните линии
    верха, центров и низа. Оси и габариты каждого окна в тройке одинаковы.
    Цвет и камера совпадают.</p>
    <p><strong>Граница вывода.</strong> Мы проверяли, что измеритель различает и где ошибается.
    Выбор людей ещё предстоит проверить.</p></div></section>"""


def table(h):
    with Path("docs/hybrid/d36-rows.tsv").open() as stream:
        data = [
            r
            for r in csv.DictReader(stream, delimiter="\t")
            if r["home"] == str(h) and r["mm"] == "140"
        ]
    out = "<table><tr><th>Правило</th><th>Верх</th><th>Центр</th><th>Низ</th></tr>"
    for label, row in zip(["По верху", "По центру", "По низу"], data, strict=True):
        cells = "".join(f"<td>{row[k]}</td>" for k in ("top", "middle", "low"))
        out += f"<tr><td>{label}</td>{cells}</tr>"
    return out + "</table>"


def house(h):
    title, note = NOTES[h - 1]
    row = frame(h, "top", 7, "А　 /　 Общий верх") + frame(h, "middle", 7, "Б　 /　 Общий центр")
    row += frame(h, "low", 7, "В　 /　 Общий низ")
    side = frame(h, "top", 0 if h > 2 else 1, "Тот же дом с участка")
    return f"""<section>{header(h + 1)}<h1>{NAMES[h - 1]}</h1>
    <p><strong>{title}.</strong> {note}</p><div class="grid">{row}</div>
    <div class="two">{side}<div><h2>Разброс отметок в ряду, мм</h2>{table(h)}
    <p>Ноль означает, что соответствующие точки всех окон лежат на одной линии.</p>
    <aside>Средняя высота центров остаётся 1,50 м от пола этажа. В каждой версии
    сохраняется площадь оконных проёмов. Деревья убраны на трёх прямых видах.</aside>
    </div></div></section>"""


def lantern():
    row = "".join(
        frame(6, key, 0, label)
        for key, label in [
            ("sparse", "Крупные секции"),
            ("source", "Исходный ритм"),
            ("dense", "Мелкие секции"),
        ]
    )
    palette = frame(6, "chalk", 1, "Светлая гамма") + frame(6, "timber", 1, "Тёмная гамма")
    return f"""<section>{header(7)}<h1>Фонарь</h1><p>{NOTES[5][1]}</p>
    <div class="grid">{row}{palette}<aside><h2>Когда ответ невозможен</h2>
    <p>На одной грани зала нет второго окна для сравнения. Объединение разных граней
    уже отвечает на другой вопрос.</p><p>Здесь сравниваем деление рам и тона стен.</p>
    </aside></div></section>"""


def conclusion():
    return f"""<section>{header(8)}<h1>Где оценщик ошибается</h1>
    <div class="two"><div>{frame(1, "source", 5, "Исходный ряд с одинаковыми окнами")}
    <h2>У этого ряда три общие линии</h2>
    <p>Совпадают верх, центр и низ. Геометрия не позволяет выбрать одно правило.
    Для проверки нужны окна разной высоты на одной грани.</p></div>
    <div><aside><h2>765 ложных ответов из 5 000</h2>
    <p>В симуляции границы одинаковых окон измеряли с независимой ошибкой до 20 мм.
    При допуске 25 мм программа 594 раза выбрала центр, 85 раз верх и 86 раз низ.</p>
    <p>Допуск 40 мм убрал эту ошибку на одинаковых окнах. Но на смешанных рядах с размахом
    высот 60 мм число ложных выборов выросло со 102 до 1 043 из 5 000. Шум синтетический.
    </p></aside>
    <h2>Что видит наблюдатель</h2>
    <p>На исходном общем виде в 12 из 30 сравнений рядов нет пикселя с разницей
    хотя бы 24 из 255 по одному каналу. На прямом виде без деревьев разница есть во всех 30.
    Это пять домов, три пары на дом и два оформления.</p>
    <h2>Как продолжить</h2>
    <p>Открыть pairs.html до просмотра подписей. Сопоставить слепой выбор людей
    с простыми правилами и отдельно проверить новые дома. Не считать отказ ошибкой проекта.</p>
    </div></div></section>"""


def main():
    pages = [cover(), *map(house, range(1, 6)), lantern(), conclusion()]
    path = ROOT / "album.html"
    path.write_text(f'<!doctype html><meta charset="utf-8"><style>{STYLE}</style>' + "".join(pages))
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(offline=True)
        page.goto(path.as_uri())
        page.evaluate("Promise.all(Array.from(document.images, i=>i.decode()))")
        if page.evaluate(
            "Array.from(document.querySelectorAll('section')).some("
            "s=>s.scrollHeight>s.clientHeight+1)"
        ):
            raise ValueError("Переполнение страницы")
        page.pdf(path=ROOT / "D36.pdf", prefer_css_page_size=True, print_background=True)
        browser.close()


if __name__ == "__main__":
    main()
