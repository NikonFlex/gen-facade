"""D37. Две независимые проверки на синтетике, без оптимизации весов."""

import tomllib
from html import escape
from pathlib import Path

import torch

from genfacade.color_harmony import score
from genfacade.schema import PaletteRole
from tools.hybrid.fresh import vocab
from tools.hybrid.fresh.atelier import REPORT, collection, export
from tools.hybrid.fresh.atelier_train import SAVE, Model, batch, control, metrics


def rotations(x):
    for i in range(4):
        t = x.clone()
        t[:, 6:10] = x[:, 6:10].roll(i, 1)
        yield t


def swap(p):
    return {**p, "roof": p["trim"], "trim": p["roof"]}


@torch.no_grad()
def probe():
    homes = [h for h in collection() if h["split"] == vocab.TEST]
    x, g, y, _ = batch(homes)
    for seed in (28, 128, 228):
        net = Model(True).eval()
        for suffix in ("", "compassless"):
            net.load_state_dict(torch.load(SAVE / f"{seed}-1-0{suffix}.pt", weights_only=True))
            predictions = torch.stack([net(control(t, suffix), g) for t in rotations(x)])
            modes = {suffix or "original": predictions}
            if not suffix:
                modes["ensemble"] = torch.stack([predictions.roll(i, 0).mean(0) for i in range(4)])
            for method, outputs in modes.items():
                for turn, p in enumerate(outputs):
                    yield dict(
                        seed=seed,
                        method=method,
                        turn=turn,
                        houses=len(homes),
                        windows=len(x),
                        drift_mm=metrics(p, outputs[0], g, x[:, 5] + 3)["mae"],
                        **metrics(p, y, g, x[:, 5] + 3),
                    )


def themes():
    cfg = tomllib.loads(Path("genfacade/config/styles.toml").read_text())
    for style, block in cfg["styles"].items():
        for theme in block["theme"]:
            colors = theme["colors"]
            a, b = [
                score({PaletteRole(k): v for k, v in p.items()}, style)
                for p in (colors, swap(colors))
            ]
            yield dict(
                style=style,
                name=theme["name"],
                **colors,
                door=theme["accent_trim"],
                original=a,
                swapped=b,
            )


def facade(p):
    return f"""<svg viewBox="0 0 360 200" xmlns="http://www.w3.org/2000/svg">
    <path fill="{p["main"]}" d="M32 80H328V177H32Z"/>
    <path fill="{p["accent"]}" d="M142 80H218V177H142Z"/>
    <path fill="{p["plinth"]}" d="M32 167H328V178H32Z"/>
    <path fill="{p["roof"]}" stroke="#29272055" d="M14 84L83 20H277L346 84Z"/>
    <path opacity=".13" d="M32 84H328V94H32Z"/>
    <path fill="{p["door"]}" d="M160 103H200V178H160Z"/>
    <path stroke="#eee" stroke-width="2" d="M193 139v11"/>
    <g fill="#4a6471" stroke="{p["trim"]}" stroke-width="5">
    <path d="M55 104H119V151H55Z M241 104H305V151H241Z"/>
    <path d="M87 104V151M273 104V151"/></g>
    <path stroke="#29272055" d="M10 178H350"/></svg>"""


def gallery(rows):
    cards = []
    for r in rows:
        cards.append(f"""<section><small>{escape(r["style"])}</small>
        <h2>{escape(r["name"])}</h2><div>
        <figure>{facade(r)}А · исходная · {r["original"]:.4f}</figure>
        <figure>{facade(swap(r))}Б · обмен · {r["swapped"]:.4f}</figure></div></section>""")
    return (
        """<!doctype html><html lang="ru"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>D37 · Палитры</title><style>
    body{max-width:900px;margin:4vw auto;padding:0 14px;background:#f4f2ee;color:#27332e;
    font:16px/1.45 system-ui}section{border-top:1px solid #ccc;padding:20px 0}
    div{display:flex}figure{width:50%;margin:0;text-align:center;font-size:clamp(12px,2vw,16px)}
    h2{margin:0;font-size:19px}small{color:#426858;text-transform:uppercase;letter-spacing:2px}
    svg{display:block;width:100%}</style><small>D37 · Проверка палитр</small>
    <h1>Что видит оценщик цвета?</h1>
    <p>Справа цвета кровли и оконных рам поменялись местами. Число под фасадом — балл
    гармонии от 0 до 1. Во всех парах одна условная схема, чтобы сравнить только цвет.
    Название относится к исходной теме. Фактура и освещение не моделируются.</p>"""
        + "".join(cards)
        + "</html>"
    )


if __name__ == "__main__":
    torch.set_num_threads(1)
    rows = list(themes())
    export(rows, REPORT / "d37-colors.tsv")
    Path("tmp/hybrid/fresh/D37.html").write_text(gallery(rows))
    export(list(probe()), REPORT / "d37-turns.tsv")
