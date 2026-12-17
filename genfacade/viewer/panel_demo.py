"""Искусственные цветные листы и планы для проверки опросника без данных прогона."""

import json

from PIL import Image, ImageDraw

from genfacade.metrics import human_study
from genfacade.schema import Mode

INK = "#263b49"
WALLS = ("#ead2ab", "#e7b796", "#e9e5d8", "#cedcc9", "#d0dae7")


def _wall(draw, origin, style, entrance, broken=False):
    x, y = origin
    draw.rectangle((x, y, x + 420, y + 180), WALLS[style], INK, 3)
    draw.polygon([(x - 10, y), (x + 62, y - 53), (x + 358, y - 53),
                  (x + 430, y)], "#495c69", INK, 3)
    for dy in (12, 100):
        for step in range(5):
            a = x + 22 + step * 80
            if broken and step == 1:
                a -= 50
            b = y + dy
            if entrance and dy == 100 and step == 2:
                draw.rectangle((a, b, a + 54, b + 80), "#995d40", INK, 3)
            else:
                width = 46 + style * 4
                draw.rectangle((a, b, a + width, b + 60), "#a3ccdd", INK, 3)
                draw.line((a + width // 2, b, a + width // 2, b + 60), INK, 2)
    draw.line((x - 18, y + 180, x + 438, y + 180), INK, 4)


def _sheet(root, style, broken=False):
    image = Image.new("RGB", (1000, 600), "white")
    draw = ImageDraw.Draw(image)
    for i in range(4):
        _wall(draw, (40 + 500 * (i % 2), 86 + 300 * (i // 2)), style, i == 0, broken)
    name = f"sample-{style}-{broken}.png"
    image.save(root / name)
    return name


def _plan(root, mode):
    image = Image.new("RGB", (320, 320), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((20, 20, 300, 300), outline=INK, width=10)
    draw.line((20, 160, 300, 160), INK, 5)
    draw.line((160, 20, 160, 160), INK, 5)
    if mode is Mode.WITH_OPENINGS:
        for i in range(5):
            for edge in (20, 291):
                start = 40 + i * 53
                draw.rectangle((edge, start, edge + 9, start + 30), "#bbe0f4")
                color = "#995d40" if i == 2 and edge == 291 else "#bbe0f4"
                draw.rectangle((start, edge, start + 30, edge + 9), color)
    name = f"{mode}.png"
    image.save(root / name)
    return name


def controls(root):
    plan = _plan(root, Mode.BLIND)
    return [dict(plan=plan, task="Два этажа, вход на первом фасаде. Проёмы не пересекаются.",
                 sheets=dict(intact=_sheet(root, i), broken=_sheet(root, i, True)))
            for i in range(4)]


def build(root, size):
    design = human_study.DESIGNS[size]
    plans = {mode: _plan(root, mode) for mode in human_study.MODES}
    sheets = [_sheet(root, i) for i in range(len(design.methods))]

    def card(mode, pair):
        return dict(task="Двухэтажный дом с вальмовой крышей. Вход на первом фасаде.",
                    plan=plans[mode], sheets=pair)

    houses = {}
    for i in range(design.houses):
        variants = sheets[i % len(sheets):] + sheets[:i % len(sheets)]
        pair = dict(zip(design.methods, variants, strict=True))
        houses[f"demo-{i}"] = {mode: card(mode, pair) for mode in plans}
    (root / "manifest.json").write_text(json.dumps(dict(size=size, houses=houses,
                                                      controls=controls(root))))
