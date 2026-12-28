"""Локальная форма владельца. Закрытый ключ не встраивается."""

# ruff: noqa: S101
import hashlib
import json
import random
import sys
from pathlib import Path

from measure import BASE, HERE, SEEDS, TARGET, diff, rects, trials, walls


def drawing(plan):
    sides = list(walls(plan))
    scale = min(275 / max(w for _, w, _ in sides), 113 / sides[0][2])
    step = sides[0][2] * scale + 32
    svg = [f'<svg viewBox="0 0 640 {step * (len(sides) // 2) + 6}" aria-hidden="true">']
    for i, (name, width, height) in enumerate(sides):
        x = i % 2 * 320 + 160 - width * scale / 2
        y = i // 2 * step + 24
        svg.append(f'<g transform="translate({x} {y})"><text y="-7">{i + 1} · {width:.1f} м</text>')
        svg.append(f'<g transform="scale({scale})"><rect width="{width}" height="{height}"/>')
        for side, u, v, right, top, door in sorted(rects(plan)):
            if side == name:
                kind = "door" if door else "pane"
                svg.append(
                    f'<rect class="{kind}" x="{u}" y="{height - top}" '
                    f'width="{right - u}" height="{top - v}"/>'
                )
        svg.append("</g></g>")
    return "".join(svg) + "</svg>"


def deck(root):
    rng = random.Random(935)  # noqa: S311
    rows = [(k, p) for k, _, p in trials(root, SEEDS[0], BASE) if all(p) and diff(*p)]
    rng.shuffle(rows)
    flips = [i % 2 for i in range(len(rows))]
    rng.shuffle(flips)
    cards, key = [], []
    for (house, plans), flip in zip(rows, flips, strict=True):
        cards.append([drawing(plans[flip]), drawing(plans[1 - flip])])
        key.append(dict(house=house, left=(BASE, TARGET)[flip], kind="main"))
    assert len(cards) == 15
    for pos, index in ((16, 3), (12, 1), (7, 5)):
        same = pos == 7
        cards.insert(pos, [cards[index][1], cards[index][int(same)]])
        key.insert(pos, dict(kind="same" if same else "reverse", source=index))
    return cards, key


def main(root, out):
    out.mkdir(exist_ok=True, parents=True)
    cards, key = deck(root)
    body = json.dumps(cards, ensure_ascii=False)
    template = (HERE / "owner.html").read_text()
    version = hashlib.sha256((body + template).encode()).hexdigest()[:16]
    html = template.replace("/*CARDS*/null", body).replace("VERSION", version)
    (out / "pilot935.html").write_text(html)
    (out / "private.json").write_text(json.dumps(dict(version=version, key=key)))


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
