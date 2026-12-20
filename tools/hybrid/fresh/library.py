"""Автономные карточки из литературных реестров gf#781 и gf#782."""

import csv
import json
import re
from pathlib import Path

from tools.hybrid.fresh.reading import explain

IJS = Path("docs/ijs")
GEN = Path("docs/generation-study")
TOPICS = dict(
    judges="Выбор людей",
    perception="Восприятие",
    rhythm="Ритм и форма",
    rooms="Комнаты и окна",
    joint="Вход и сад",
    terraces="Террасы",
    massing="Объём",
    grammars="Правила композиции",
    sources="Дома и местные нормы",
)
STATUS = {
    "Т": "Разделы текста",
    "А": "Аннотация",
    "Р": "Руководство",
    "М": "Расчёт",
    "Н": "Работа или статистика",
    "К": "Описание или архив",
}
HEADS = {
    "EV01": "Угадывают ли архитекторы предпочтения жителей?",
    "EV02": "40 домов глазами двух групп в Брно",
    "EV03": "Знакомость, интерес и предпочтение",
    "EV04": "Как меняется вкус между группами",
    "EV05": "Канадские дома глазами жителей трёх стран",
    "EV06": "Старение отделки на домах Киото",
    "EV07": "Что важнее для оценки конкретного дома",
    "EV08": "Как практики предсказывали ответы публики",
    "EV09": "Оценки многоквартирного жилья",
    "V01": "Куда смотрят люди, когда в окне отражается дерево?",
    "V02": "Какие части дома замечают зрители",
    "V03": "Сколько сложности нравится зрителю?",
    "V04": "Сложность поверхности, силуэта и рельефа",
    "V05": "Типовые дома Джокьякарты",
    "V06": "Плотность деталей на фасаде",
    "V07": "Интерес к покупке небольшого дома",
    "V08": "Изменения рядных домов в Малайзии",
    "V09": "Оценки жилых фасадов Тегерана",
    "V10": "Как объясняют свой выбор архитекторы",
    "V11": "Визуальное равновесие на примере мечетей",
    "V12": "Когда проём ставят на оси фронтона",
    "W01": "Что считать террасой в японском доме с двором",
    "RY01": "Как менялись крыши японских домов",
    "M01": "Балкон и выступ на домах Самсуна",
    "G01": "Правила девяти исторических фасадов Бразилии",
    "X3": "Что заметили на 900 изображениях домов",
    "U5": "Как оценивали 2000 фотографий домов",
    "X4": "Исходные материалы экспериментов Pohlmann",
}
EXTRA = {
    "W01": "В выборке 121 японский дом с двором из архитектурных журналов за 1950–2008 годы. "
    "К террасам отнесены в том числе балконы и сады на крыше. Двор учитывается отдельно. "
    "Выборка ограничена плотной застройкой и редакционным отбором.",
    "RY01": "У 2093 из 4473 распознанных крыш был скат. Изменённые формы выделены у 126 из 852 "
    "примеров подвыборки. Это разные знаменатели. Источник — два японских журнала.",
    "M01": "В обзоре 64 исторических домов Самсуна для 20 случаев удалось установить, как "
    "расположены балкон и выступ. В семи на разных сторонах балкон был спереди, "
    "ещё в семи спереди был выступ. Описание относится к местной застройке.",
    "G01": "Авторы обмерили девять сохранившихся домов и воспроизвели их фасады. Показаны "
    "новые варианты. Воспроизведение исходной девятки само по себе не проверяет перенос.",
}
LINK = re.compile(r"\[([^\]]+)\]\(([^()\s]*(?:\([^)]*\)[^()\s]*)*)\)")


def clean(text):
    return LINK.sub(r"\1", text).replace("**", "").replace(chr(96), "").strip()


SPECIAL = {
    "JD01": "Разделы текста",
    "JD02": "Аннотация",
    "JD03": "Разделы текста",
    "JD04": "Аннотация и рисунок",
    "JD05": "Аннотация",
    "JD06": "Интервью из архива",
    "W02": "Опрос",
    "W03": "Аннотация",
    "W04": "Руководство",
    "W05": "Статистика",
    "W06": "Разделы текста",
    "W07": "Интервью",
    "W08": "Описание дома",
    "W09": "Описание дома",
    "W10": "Разделы текста",
}


def evidence(code, meta):
    if code in EXTRA:
        return "Разделы текста"
    mark = re.search(r" · ([ТАРМНК])(?:[., ]|$)", meta)
    return STATUS[mark[1]] if mark else SPECIAL[code]


def literature():
    for source, topic in TOPICS.items():
        for line in (IJS / f"{source}.md").read_text().splitlines():
            if match := re.match(r"\[проверено\] (W01|RY01|M01|G01) · ", line):
                code = match[1]
                meta, body, note = line[match.end() :].split("). ", 1)[0] + ")", EXTRA[code], ""
                if code == "G01":
                    meta += " · " + line.split("). ", 1)[1].split("). ", 1)[0] + ")"
            elif re.match(r"^\| [A-Z]+\d+", line):
                code, *cells = line.strip(" |").split(" | ")
                note = ""
                if source == "sources":
                    place, author, ref, status, body = cells
                    meta = f"{author} · {ref} · {status}"
                elif source == "joint":
                    code, meta = code.split(" · ", 1)
                    body = cells[0]
                elif source == "perception":
                    meta, body, note = cells
                else:
                    meta, body = cells
            else:
                continue
            if code == "V01":
                meta += (
                    " · [PDF, с. 209–214]"
                    "(https://www.jstage.jst.go.jp/article/jaabe/15/2/15_209/_pdf)"
                )
                meta += " · [Фотографии House R у бюро](https://bevkperovic.com/project/house-r/)"
                body = (
                    "House R, Словения. На исходном снимке среднее внимание к окну составило "
                    "4,89, к двери 8,16. После добавления отражения дерева в другой группе "
                    "получили 9,12 и 7,89. Группы по 27 и 28 человек. Это единицы Gaze Data."
                )
                note = (
                    "Из этих средних нельзя заключить, какой фасад красивее или где быстрее "
                    "нашли вход. Студенты не представляют всех практикующих архитекторов."
                )
            links = [
                (t, u)
                for t, u in LINK.findall(meta + " " + body + " " + note)
                if u.startswith("http")
            ]
            title = HEADS.get(code, place if source == "sources" else links[0][0])
            status = evidence(code, meta)
            yield dict(
                id=code,
                section=0,
                topic=topic,
                title=clean(title),
                meta=clean(meta),
                body=clean(body),
                note=clean(note),
                links=links,
                status=status,
            )


def table(path):
    with path.open() as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def cards():
    items = list(literature())
    index = {}
    for line in (GEN / "catalog.md").read_text().splitlines():
        if line.startswith("## "):
            topic = line[3:]
        if m := re.search(r" · ([A-Z]\d+\.\d+) · ([^|]+) \|", line):
            index[m[1]] = topic, m[2].capitalize()
    for r in table(GEN / "cards.tsv"):
        topic, status = index[r["hit"]]
        items.append(
            dict(
                id=r["hit"],
                section=1,
                topic=topic,
                title=r["work"],
                status=status,
                body=r["mechanism"],
                meta=r["test"],
                note=r["limit"],
                links=[("Открыть источник", r["url"])],
            )
        )
    routes = {r["id"]: r for r in table(IJS / "routes.tsv")}
    criteria = table(IJS / "criteria.tsv")
    for r in criteria:
        route = routes[r["id"]]
        items.append(
            dict(
                id=r["id"],
                section=2,
                topic=r["group"],
                title=r["question"],
                status="Гипотеза",
                body=route["next_measure"],
                meta=route["route"],
                note=r["condition"],
                links=[],
                related=r["compare"],
            )
        )
    return explain(items, routes, criteria)


def render(items):
    return (
        Path(__file__)
        .with_suffix(".html")
        .read_text()
        .replace("__CARDS__", json.dumps(items, ensure_ascii=False).replace("<", r"\u003c"))
    )


if __name__ == "__main__":
    dest = Path("tmp/hybrid/fresh/handout/library.html")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(render(cards()))
