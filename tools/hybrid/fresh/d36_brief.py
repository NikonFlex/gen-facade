"""One-page readout of the project-only checks, with no participant data."""

import csv
from collections import Counter
from pathlib import Path

from playwright.sync_api import sync_playwright

from tools.hybrid.fresh.d36_sweep import ROOT

NAMES = {
    "fixed": "Фиксированные отметки",
    "prop": "Доли высоты этажа",
    "average": "Среднее из обучения",
    "point": "Сеть по одному окну",
    "group": "Сеть со связями окон",
}
CSS = """
@page{size:210mm 297mm;margin:0}*{box-sizing:border-box}
body{margin:0;background:#f8f8f2;color:#1c342e;font:16px/1.43 Arial,sans-serif}
main{max-width:790px;margin:auto;padding:35px 40px}
header{border-bottom:1px solid #bec9bc;padding-bottom:12px;letter-spacing:1px}
header,small{font:600 13px/1.5 monospace;color:#245948}
h1,h2{font:normal 37px/1.1 Georgia,serif;letter-spacing:-.7px;margin:22px 0 11px}
h2{font-size:26px}p{margin:9px 0 15px}
.row{display:grid;grid-template-columns:31fr 34fr 35fr;gap:12px;border-bottom:1px solid #d5dacd;
align-items:center;padding:10px 0;font-size:15px}
.cell{display:flex;align-items:center;gap:6px}
i{display:inline-block;height:15px;background:#276e5b}.cell:last-child i{background:#b55831}
strong{color:#a63f22}aside{background:#e8ede1;padding:13px 18px;border-radius:8px}
aside h2{margin-top:0}aside p:last-child{margin-bottom:0}
footer{font-size:13px;color:#496258;margin-top:18px}
@media screen and (max-width:600px){main{padding:18px}h1{font-size:29px}
.row,.row small{font-size:12px}.row{gap:7px}.cell i{max-width:60%}}
"""


def read(name):
    with Path(f"docs/hybrid/d36-{name}.tsv").open() as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def bars():
    output = ""
    for row in read("transfer"):
        if row["metric"] != "mae" or row["code"] != "none":
            continue
        name = NAMES[row["method"]]
        output += f'<div class="row"><span>{name}</span>'
        for field in ("heldout", "families"):
            value = float(row[field])
            output += f'<div class="cell"><i style="width:{value / 5}%"></i>{value:.0f}</div>'
        output += "</div>"
    return output


def main():
    rows = read("external-rows")
    counts = Counter(r["mm25"] for r in rows)
    if counts != {"ambiguous": 11, "other": 2, "few": 7, "top": 1}:
        raise ValueError("Изменились условия опыта")
    html = f"""<!doctype html><html lang="ru"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Как проверить генератор по чертежам</title><style>{CSS}</style><main>
    <header>GENFACADE　 /　 D36　 /　 20.12.2026</header>
    <h1>Как проверить генератор по чертежам</h1>
    <p>Оставляем план, этажи, оси и ширину каждого окна. Скрываем высоты и проверяем,
    как точно метод восстанавливает нижний и верхний края проёма.</p>
    <h2>При смене данных меняется лидер</h2>
    <small>Средняя абсолютная ошибка, мм · меньше лучше</small>
    <div class="row"><small>Метод</small><small>Синтетика</small>
    <small>Внешние проекты</small></div>{bars()}
    <p>Сеть со связями точнее на синтетике. На четырёх знакомых проектах лучшую среднюю
    ошибку даёт простое правило. Оно ставит низ на 30%, верх на 75% высоты этажа.
    Внутри отдельных семейств выигрывают и другие методы.</p>
    <aside><h2>Что говорят 45 окон</h2>
    <p>На 21 сочетание стороны и этажа приходится семь одиночных окон и 14 рядов.
    В 11 рядах одновременно совпали верх, центр и низ. В двух не совпала ни одна линия.
    <strong>Только один ряд однозначно указывает на общий верх.</strong></p>
    <p>Из этой выборки нельзя вывести обязательное правило выравнивания.</p></aside>
    <h2>Следующий эксперимент</h2>
    <p>Отложить целые бюро и семейства домов. Сравнить простое правило, две сети и модель,
    которая предсказывает поправку к правилу. Проверить, снижается ли ошибка на новых
    проектах без роста числа недопустимых проёмов.</p>
    <footer>Источники — D29–30 и D36e. Синтетика включает 20 отложенных схем по четыре
    варианта. Во внешнем срезе KIT, SKR и Lev имеют равный вес, два дома Lev усреднены.
    Сети без метки стиля, три запуска. Это повторный анализ знакомых примеров.
    Предпочтения людей и эстетическое качество здесь не измерялись.</footer></main></html>"""
    file = ROOT / "D36-method.html"
    file.write_text(html)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(offline=True)
        page.goto(file.as_uri())
        page.pdf(path=ROOT / "D36-method.pdf", prefer_css_page_size=True, print_background=True)
        browser.close()


if __name__ == "__main__":
    main()
