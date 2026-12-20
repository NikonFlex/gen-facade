"""D40. Собственные синтетические модули в мм. Размеры не являются стандартами."""

from tools.hybrid.fresh import d39


def patterns():
    kinds, _ = d39.catalog()
    result = {}

    def add(key, title, model, w, h, lines, stroke=8, details=""):
        entry = kinds[model]
        color = entry["color"]
        size = (w / 1000, h / 1000)
        drawing = (
            f'<pattern id="hatch-{key}-{color[1:]}" patternUnits="userSpaceOnUse" '
            f'width="{size[0]}" height="{size[1]}" viewBox="0 0 {w} {h}">'
            f'<rect width="{w}" height="{h}" fill="{color}"/>'
            f'<path fill="none" stroke="#181818" stroke-width="{stroke}" d="{lines}"/>'
            f"{details}</pattern>"
        )
        result[key] = dict(entry, title=title, model=model, size=size, svg=drawing)

    add(
        "panel_shift",
        "Панели вразбежку",
        "concrete",
        1280,
        960,
        "M0 5H1280M0 485H1280M5 0V480M645 480V960",
        10,
    )
    add("panel_grid", "Квадратные панели", "concrete", 600, 600, "M0 6H600M6 0V600", 12)
    rivets = "".join(
        f'<circle cx="{x}" cy="{y}" r="11" fill="#181818"/>' for x in (45, 865) for y in (45, 405)
    )
    add("cassette", "Кассеты с крепежом", "metal", 900, 440, "M0 5H900M5 0V440", 10, rivets)
    add("perforated", "Перфорация вразбежку", "metal", 90, 150, "M8 37H38M53 112H83", 30)
    add("stack", "Штабельная кладка", "brick", 260, 80, "M0 4H260M4 0V80")
    add(
        "third",
        "Сдвиг на треть",
        "brick",
        300,
        240,
        "M0 4H300M0 84H300M0 164H300M4 0V80M104 80V160M204 160V240",
    )
    add("soldier", "Вертикальная кладка", "brick", 85, 270, "M0 4H85M4 0V270")
    add(
        "basket",
        "Плетёная кладка",
        "brick",
        480,
        480,
        "M0 4H480M0 244H480M4 0V480M244 0V480M0 124H240M364 0V240M124 240V480M240 364H480",
    )
    add("slats", "Рейки разной ширины", "wood", 320, 320, "M8 0V320M88 0V320M208 0V320", 16)
    add(
        "chevron",
        "Шеврон",
        "wood",
        600,
        150,
        "M3 0V150M303 0V150M0 0L300 300L600 0M0 -150L300 150L600 -150M0 -300L300 0L600 -300",
        6,
    )
    add("diamond", "Ромб", "metal", 400, 400, "M0 0L400 400M0 400L400 0", 10)
    add(
        "scales",
        "Чешуя",
        "wood",
        240,
        240,
        "M0 0Q120 240 240 0M-120 120Q0 360 120 120Q240 360 360 120",
        8,
    )
    return result


if __name__ == "__main__":
    d39.run(patterns())
