"""Измерение масштаба, запись и обратная проверка обеих масок шага 4."""

from genfacade.datasets import genplan_writer
from genfacade.schema import EPS, Mode, Side, Source
from genfacade.train import tokens
from tools.hybrid.fresh import (
    bridge32,
    bridge32_probe,
    bundle32_sides,
    run_transfer32,
    transfer32,
)
from tools.hybrid.fresh.pilot33 import check
from tools.hybrid.fresh.pilot33.check import require
from tools.hybrid.fresh.rich33 import language


def plans(house, folder, info, cfg):
    (level,) = bundle32_sides.annotations(house)
    sides = [Side.model_validate(s) for s in level["sides"]]
    thickness = house["r"]["thickness"]
    draft = bridge32.draft(sides, thickness)
    svg = genplan_writer.svg(draft, cfg.synthetic.canvas)
    (folder / "genplan.svg").write_text(svg)
    _, parsed, results = transfer32.paths(sides, thickness, svg, cfg)
    info["plan"] = results
    info["width_m"] = results[Mode.WITH_OPENINGS]["width"]
    return level, parsed


def make(house, root, info, cfg):
    level, parsed = plans(house, root, info, cfg)
    require(all(v["passed"] and not v["condition_error"] for v in info["plan"].values()), "plans")
    plan = parsed[Mode.WITH_OPENINGS].model_copy(update={"source": Source.SYNTHETIC})
    # Переиспользуем проверенную проекцию прямоугольного дома с односкатной крышей.
    folder = root / "variant"
    (folder / "description.txt").write_text(language.REQUEST)
    sample = run_transfer32._sample(house, level, plan, folder)
    sample.id = "a1-1-grid"
    sheet = sample.sheet
    check.valid(sheet, "source", cfg)
    check.fixed(sheet)
    labels = transfer32.source_labels(sheet, house, level)
    labels["opening_m"] = transfer32.opening_error(sheet, house, level)
    require(
        labels["zones"] == 8 and max(labels["roof_error_m"], labels["opening_m"]) <= EPS, "source"
    )
    require(
        run_transfer32._check_palette(sample, house, {"main": "plaster", "plinth": "plaster"}),
        "palette",
    )
    labels["assumed"] = {"plinth": "plaster"}
    require(run_transfer32._check_sheet(sample, cfg, root), "svg")
    info["labels"] = labels
    return sample, parsed


def encode(sample, parsed, root, cfg):
    loaded = bridge32_probe.load_sample(sample, cfg, root / "samples")
    rows = loaded.parts[sample.split]
    require(len(rows.mode) == 2 and set(rows.mode) == set(Mode), "modes")
    require(not any(len(p.ids) for k, p in loaded.parts.items() if k != sample.split), "split")
    results = {}
    for ids, at, mode in zip(rows.ids, rows.answer_at, rows.mode, strict=True):
        words = [loaded.words[i] for i in ids]
        result = transfer32.mode_check(sample, parsed[mode], (words, at, mode), cfg)
        require(at == words.index(tokens.Mark.ANSWER), "boundary")
        # Независимый проход по условию из SVG, со стражем и контролем зон.
        checked = check.readback(sample, parsed[mode], mode, cfg)
        require(checked["hashes"] == {sample.id: check.digest(words)}, "loaded")
        require(max(checked["opening_m"], checked["zone_m"]) <= EPS, "delta")
        require(result["passed"], "decoded")
        (root / f"{mode}.txt").write_text(" ".join(words[:at]) + "\n" + " ".join(words[at:]) + "\n")
        results[mode] = {"mode": mode, **result, **checked}
    return [results[Mode.BLIND], results[Mode.WITH_OPENINGS]]
