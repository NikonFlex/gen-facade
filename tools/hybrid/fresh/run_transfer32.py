"""Reproduce the original studio example and a declared, grid-aligned control."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from genfacade import config
from genfacade.datasets import genplan_writer
from genfacade.metrics.prompt import ClaimKind
from genfacade.render import parse, svg
from genfacade.schema import EPS, ElementClass, Mode, Side
from genfacade.train import tokens
from tools.hybrid.fresh import bridge32, bridge32_probe, bundle32_sides, transfer32


def _control(folder):
    h = json.loads((folder / "house.json").read_bytes())
    brief = json.loads((folder / "brief.json").read_bytes())
    if [wall["openings"] for wall in h["walls"]] != brief["fixed"]:
        raise ValueError("Изменены контрольные проёмы")
    if h.get("decor") or h["c"]["material"] != brief["main"]:
        raise ValueError("Изменена контрольная отделка")
    return h, bundle32_sides.annotations(h)[0], brief


def _check_palette(sample, house, brief):
    for material in sample.sheet.spec.materials:
        if (
            material.kind != brief.get(material.id)
            or material.color != house["colors"][material.id]
        ):
            return False
    return {m.id for m in sample.sheet.spec.materials} == {"plinth", "main"}


def _roundtrip(sample, plans, root, cfg):
    loaded = bridge32_probe.load_sample(sample, cfg, root)
    rows = loaded.parts[sample.split]
    if len(rows.mode) != 2 or set(rows.mode) != set(Mode):
        raise ValueError("Пропуск или повтор режима")
    reports = {}
    for ids, at, mode in zip(rows.ids, rows.answer_at, rows.mode, strict=True):
        words = [loaded.words[i] for i in ids]
        result = transfer32.mode_check(sample, plans[mode], (words, at, mode), cfg)
        bare = tokens.given_sides(tokens.bare(sample.sheet), mode)
        failure = bridge32_probe._guard(ids[at:], loaded.words, (bare, mode), cfg)
        reports[mode] = result | {"guard": failure, "passed": result["passed"] and failure is None}
    return reports


def _check_sheet(sample, cfg, root):
    text = svg.sheet_svg(sample.sheet, cfg, annotations=False)
    parsed = parse.parse_sheet_svg(text, unique_sides=True)
    view = sample.sheet.model_copy(deep=True)
    if set(parsed) != set(range(4)):
        raise ValueError("Нет всех фасадов в SVG")
    for wall in view.facades:
        wall.elements, wall.zones = parsed[wall.side.index]
    delta = transfer32.compare_labels(sample.sheet, view)
    (root / "facades.svg").write_text(text)
    return max(delta.values()) <= EPS


def _sample(house, level, plan, folder):
    raw = bridge32_probe.nominal(house, level, plan, folder)
    sample = bridge32_probe.projection(raw, house, level)
    replaced = {
        (p["wall"], p["opening"]) for p in house.get("decor", {}).get("parts", []) if "cut" in p
    }
    for wall, index in zip(sample.sheet.facades, level["walls"], strict=True):
        details = house["metrics"]["details"][index]["items"]
        for i, (element, item) in enumerate(zip(wall.elements, details, strict=True)):
            if element.cls is ElementClass.WINDOW and (index, i) not in replaced:
                element.variant = transfer32.frame(item["cells"])
    return sample


def _check(sample, plans, root, cfg):
    modes = _roundtrip(sample, plans, root, cfg)
    render = _check_sheet(sample, cfg, root)
    violations = bridge32_probe.issues(sample.sheet, cfg)
    checked = transfer32.claims(sample.texts[0].text, sample.sheet, cfg)
    return {"modes": modes, "render": render, "validation": violations, "claims": checked}


def run(folder, root, cfg, control):
    root.mkdir(exist_ok=False, parents=True)
    if control:
        h, level, brief = _control(folder)
    else:
        h, levels, _ = bridge32_probe.read(folder)
        level, brief = levels[0], {"main": h["c"]["material"]}
    sides = [Side.model_validate(s) for s in level["sides"]]
    thickness = h["r"]["thickness"]
    draft = bridge32.draft(sides, thickness)
    content = genplan_writer.svg(draft, cfg.synthetic.canvas)
    (root / "genplan.svg").write_text(content)
    metrics, parsed, summary = transfer32.paths(sides, thickness, content, cfg)
    plans = parsed if control else metrics
    sample = _sample(h, level, plans[Mode.WITH_OPENINGS], folder)
    result = _check(sample, plans, root, cfg)
    result.update(transfer32.source_labels(sample.sheet, h, level))
    result["openings_m"] = transfer32.opening_error(sample.sheet, h, level)
    result["plan"] = summary
    result["palette"] = _check_palette(sample, h, brief)
    result["route"] = "svg" if control else "metric"
    if control:
        result["extra_door"] = transfer32.extra_door(sides, thickness)
    result["layout_passed"] = accepted(result)
    result["training_eligible"] = False
    return result


def accepted(result):
    return (
        result["render"]
        and result["palette"]
        and not result["validation"]
        and transfer32.modes_pass(result["plan"])
        and all(p["passed"] and not p["condition_error"] for p in result["plan"].values())
        and transfer32.modes_pass(result["modes"])
        and result["roof_error_m"] <= EPS
        and result["openings_m"] <= EPS
        and result["zones"] == 8
        and [c["kind"] for c in result["claims"]]
        == [ClaimKind.FLOORS, ClaimKind.ROOF, ClaimKind.TOTAL_WINDOWS]
        and all(c["passed"] for c in result["claims"])
    )


def main(source, fixture, out):
    if out.exists():
        raise FileExistsError(out)
    cfg = config.load()
    with TemporaryDirectory(dir=out.parent) as tmp:
        path = Path(tmp)
        summary = {
            "original": run(source, path / "original", cfg, False),
            "control": run(fixture, path / "control", cfg, True),
        }
        (path / "transfer.json").write_text(
            json.dumps(summary, indent=2, ensure_ascii=False) + "\n"
        )
        path.rename(out)


if __name__ == "__main__":
    main(*(Path(x) for x in sys.argv[1:]))
