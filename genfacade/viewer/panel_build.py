"""Сборка закрытой панели из сохранённых JSON gf#724 без запуска генераторов."""

import argparse
import json
from pathlib import Path

from PIL import Image

from genfacade import config, unfold
from genfacade.metrics import human_study
from genfacade.render import plan_svg, preview, svg
from genfacade.schema import (
    OPENINGS,
    FacadeSheet,
    MaterialZone,
    Mode,
    OpeningVariant,
    Plan,
    PlanOpening,
    Rect,
    Source,
    VariantKind,
    ZoneRole,
)
from genfacade.viewer import panel_demo, panel_material

PANELS = {d.houses: size for size, d in human_study.DESIGNS.items() if d.rivals == 3}
SHAPES = (VariantKind.SLOPE, VariantKind.ARCH, VariantKind.OVAL)
WIDTH = 1800


def neutral(base, answer):
    """На общей развёртке оставить геометрию проёмов, включая непрямоугольные."""
    result = base.model_copy(deep=True)
    # Лестницы и водостоки обходят проёмы и могут менять габариты ячеек.
    result.spec.porch_roofs = []
    result.spec.gutters = False
    for wall, source in zip(result.facades, answer.facades, strict=True):
        if wall.side.index != source.side.index:
            raise ValueError("Разный порядок сторон")
        wall.zones = [MaterialZone(shape=wall.silhouette, role=ZoneRole.MAIN, material="main")]
        wall.elements = []
        for element in source.elements:
            if element.cls not in OPENINGS:
                continue
            variant = element.variant
            shape = (
                OpeningVariant(kind=variant.kind) if variant and variant.kind in SHAPES else None
            )
            wall.elements.append(element.model_copy(update={"variant": shape, "material": None}))
    return result


def _plan(sheet):
    sides = [wall.side for wall in sheet.facades]
    outline = unfold.plan_corners(sides)
    plan = Plan(outline=outline, sides=sides, walls=[], source=Source.MANUAL, scale_m_per_px=1)
    for side in sides:
        for opening in side.openings:
            a = plan_svg._along(outline, side, opening.x_m, -0.1)
            b = plan_svg._along(outline, side, opening.x_m + opening.width_m, 0.1)
            x, y = sorted((a[0], b[0])), sorted((a[1], b[1]))
            rect = Rect(x0_m=x[0], x1_m=x[1], y0_m=y[0], y1_m=y[1])
            plan.openings.append(PlanOpening(kind=opening.kind, rect=rect))
    return plan


def _png(root, name, doc):
    path = root / f"{name}.svg"
    path.write_text(doc)
    if not preview.to_png(path, path.with_suffix(".png"), WIDTH):
        raise RuntimeError("Нужен rsvg-convert или cairosvg")
    return f"{name}.png"


def _card(paths, key, available, cfg):
    source, root = paths
    house, mode = key
    stem = f"{house}.json"
    base = FacadeSheet.model_validate_json((source / mode / "input" / stem).read_bytes())
    plan = _png(root, f"{mode}-{house}-plan", plan_svg.plan_svg(_plan(base), cfg))
    roof = cfg.drawing.labels.roof[base.spec.roof.kind]
    task = (
        f"Этажей — {base.spec.floors}, крыша {roof}. Окна на каждом этаже. "
        "Сохраните заданные проёмы. Проверьте все стороны и отсутствие наложений."
    )
    card = panel_material.Card(plan=plan, task=task, sheets={})
    for method, expected in {"anchor": True, **available}.items():
        data = json.loads((source / mode / method / stem).read_bytes())
        if expected != ("refusal" not in data):
            raise ValueError(f"Расхождение с описью {key} {method}")
        if not expected:
            card.unavailable[method] = human_study.Skip.REFUSED
            continue
        sheet = neutral(base, FacadeSheet.model_validate(data))
        doc = svg.sheet_svg(sheet, cfg, annotations=False)
        card.sheets[method] = _png(root, f"{mode}-{house}-{method}", doc)
        row = "owl-snap" if method == "raster" else method
        card.reports[method] = json.loads((source / "reports" / mode / row / stem).read_bytes())
    return card


def _qa(root, cards):
    methods = human_study.DESIGNS[12].methods
    board = Image.new("RGB", (1600, 1200), "white")
    for row, card in enumerate(cards):
        for col, method in enumerate(methods):
            if method in card.sheets:
                with Image.open(root / card.sheets[method]) as image:
                    image.thumbnail((400, 300))
                    board.paste(image, (400 * col, 300 * row), image.convert("RGBA"))
    board.save(root / "qa.png")


def build(source, root, houses=32):
    size = PANELS[houses]
    rows = json.loads((source / f"panel{houses}.json").read_bytes())
    pairs = {}
    for row in rows:
        key = row["id"], Mode(row["mode"])
        pairs.setdefault(key, {})[row["challenger"]] = row["available"]
    if len(pairs) != houses * 2 or any(len(group) != 3 for group in pairs.values()):
        raise ValueError("Неполная опись панели")
    root.mkdir(parents=True, exist_ok=False)
    cfg = config.load()
    cards = {}
    for key, available in pairs.items():
        cards.setdefault(key[0], {})[key[1]] = _card((source, root), key, available, cfg)
    controls = panel_demo.controls(root)
    manifest = panel_material.Manifest(size=size, houses=cards, controls=controls)
    (root / "manifest.json").write_text(manifest.model_dump_json())
    _qa(
        root,
        [card for group in cards.values() for card in group.values() if not card.unavailable][:4],
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("root", type=Path)
    parser.add_argument("--houses", type=int, choices=PANELS, default=32)
    args = parser.parse_args()
    build(args.source, args.root, args.houses)


if __name__ == "__main__":
    main()
