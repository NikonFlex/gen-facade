"""Разделение плана и ответа. Порядок окон в условии задаёт X."""
import hashlib
from pathlib import Path

from genfacade import config
from genfacade.schema import ElementClass, OpeningKind
from tools import dev_targets
from tools.hybrid.core import Box, Row


def rows(sheet, given):
    spec = sheet.spec
    for face in sheet.facades:
        side = face.side
        for i, h in enumerate(spec.floor_heights_m):
            if given and i:
                break
            base = spec.floor_levels()[i]
            gaps = tuple(sorted((o.x_m, o.width_m) for o in side.openings
                                if given and o.kind == OpeningKind.WINDOW))
            doors = [Box(o.x_m, base, o.width_m, h) for o in side.openings
                     if not i and o.kind != OpeningKind.WINDOW]
            zones = [zone(z, base, h) for z in side.forbidden]
            limits = tuple((r.x0_m, r.x1_m, r.eaves_m if i < r.floors else base)
                           for r in face.runs)
            yield Row(side.index, i + 1, 0., side.length_m, base, h, gaps,
                      tuple(sorted(doors)), limits, tuple(sorted(zones)))


def zone(z, base, h):
    y = base if z.y0_m is None else z.y0_m
    top = base + h if z.y1_m is None else z.y1_m
    return Box(z.x0_m, y, z.x1_m - z.x0_m, top - y)


def labels(sheet, given):
    result = {}
    for face in sheet.facades:
        for e in face.elements:
            if e.cls == ElementClass.WINDOW and (not given or e.floor == 1):
                key = (face.side.index, e.floor)
                result.setdefault(key, []).append(Box(e.x_m, e.y_m, e.w_m, e.h_m))
    return result


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load():
    cfg = config.load()
    homes = list(dev_targets.from_markup(cfg))
    dev_targets.check_inputs(homes)
    root = cfg.data.manual.paths.markup_dir / 'stroim'
    hashes = {s.id: digest(root / f'{s.id}.toml') for s in homes}
    hashes['groups'] = digest(dev_targets.GROUPS)
    hashes['params'] = digest(Path(__file__).with_name('params.toml'))
    return homes, tuple(cfg.baselines.genplan.window), hashes
