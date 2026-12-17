"""Парный пилот gf#724. Только первые три многоэтажных дома зафиксированного dev."""
import gc
import json
import sys
from itertools import islice
from pathlib import Path

from PIL import Image

from genfacade import config, generator
from genfacade.metrics import realtest, visual
from genfacade.schema import Device, ElementClass, FacadeSheet, Mode
from genfacade.train import tokens
from tools import dev_targets, genbase, manual_training, photo_scores

MODE = Mode.WITH_OPENINGS


def inputs(cfg):
    multi = (h for h in dev_targets.from_markup(cfg) if h.sheet.spec.floors > 1)
    return {s.id: tokens.bare(tokens.given_sides(manual_training.link(s)[0].sheet, MODE))
            for s in islice(multi, 3)}


def vector_mask(wall, spec, size, cfg):
    c = cfg.baselines.generator.cnet
    colors = {ElementClass.FACADE: c.facade, ElementClass.WINDOW: c.window,
              ElementClass.DOOR: c.door, ElementClass.GARAGE_DOOR: c.door}
    settings = cfg.metrics.visual.model_copy(update=dict(
        px_per_m=size[0] / wall.side.length_m, canvas_m=(wall.side.length_m, spec.eaves_m),
        background=c.background, colors=colors))
    openings = [e for e in wall.elements if e.cls in colors]
    image = visual.mask(wall.model_copy(update=dict(elements=openings)), spec, settings)
    return Image.fromarray(image).resize(size, Image.Resampling.NEAREST)


def prepare(homes, cfg, out):
    run = cfg.baselines.generator
    photo = "front view, realistic architectural photograph, daylight, detailed facade"
    prompts = {}
    for name, sheet in homes.items():
        data = json.loads((out / f"{name}.json").read_bytes())
        if realtest.REFUSED in data:
            print(name, data[realtest.REFUSED])
            continue
        answer = FacadeSheet.model_validate(data)
        index = max(range(len(sheet.facades)), key=lambda i: sheet.facades[i].side.length_m)
        wall = sheet.facades[index]
        predicted = next(f for f in answer.facades if f.side.index == wall.side.index)
        size = generator.size(wall, sheet.spec, run.cnet.long_side_px, cfg)
        plan = generator.control(wall, sheet.spec, *size, cfg)
        Image.fromarray(plan).save(out / f"{name}-plan.png")
        vector_mask(predicted, sheet.spec, size, cfg).save(out / f"{name}-vector.png")
        prompts[name] = generator.prompt(sheet.spec, cfg).removesuffix(run.prompt.drawing) + photo
    (out / "prompts.json").write_text(json.dumps(prompts, indent=2))
    return prompts


def render(out, prompts, cfg, sdxl):
    import numpy

    draw = genbase.sdxl_pipeline(cfg) if sdxl else genbase.cnet_pipeline(cfg)
    for name, text in prompts.items():
        for method, source in ([("sdxl", "plan")] if sdxl else
                               [("control", "plan"), ("gpt", "vector")]):
            mask = Image.open(out / f"{name}-{source}.png")
            image = draw(text, "drawing, cartoon, text, watermark", mask.size,
                         numpy.asarray(mask), cfg.baselines.generator.seed)
            image.save(out / f"{name}-{method}.png")


def main(checkpoint, out):
    import torch

    cfg = config.load()
    layout = cfg.models.layout.model_copy(update={"device": Device.CPU})
    cfg = cfg.model_copy(update={"models": cfg.models.model_copy(update={"layout": layout})})
    homes = inputs(cfg)
    settings = next(iter(realtest._layouts(cfg, {"photo": checkpoint}).values()))
    realtest.answers(homes, MODE, settings, out)
    prompts = prepare(homes, cfg, out)
    if len(prompts) < 2:
        raise ValueError("меньше двух ответов GPT")
    for sdxl in (False, True):
        render(out, prompts, cfg, sdxl)
        gc.collect()
        torch.cuda.empty_cache()
    photo_scores.run(out)


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
