"""Локальная галерея стенда. Экспортируются только рисунки и сводные показатели."""
import json
from pathlib import Path

from defusedxml import ElementTree

from genfacade import config
from genfacade.render.plan_svg import plan_svg
from genfacade.render.svg import sheet_svg
from genfacade.viewer.panel_build import _plan
from tools.hybrid.data import load
from tools.hybrid.e1 import OUT, f1
from tools.hybrid.e2 import NAMES, blind, counts, generate
from tools.hybrid.joint import assemble
from tools.hybrid.trim import decorate

ROOT = OUT / 'gallery'
PICK = ('independent', 'joint_0.0', 'joint_0.05', 'sat_0.0', 'wall_oracle_0.0')


def card(score):
    tp, fp, fn = counts(score)
    return dict(f1=f1((tp, fp, fn)), n=tp + fp, passed=score['passed'])


def save(path, doc):
    ElementTree.fromstring(doc)
    path.write_text(doc)


def export(home, record, trials, cfg):
    joint, trim = trials
    folder = ROOT / home.id
    folder.mkdir(exist_ok=True, parents=True)
    walls, plan = blind(home.sheet, cfg)
    save(folder / 'plan.svg', plan_svg(_plan(walls), cfg))
    pool = [generate(plan, k) for k in NAMES]
    images = {k: pool[NAMES.index(k)] for k in ('grid', 'sparse')}
    images['reference'] = home.sheet
    cards = {k: card(record['scores'][k]) for k in ('grid', 'sparse')}
    for k in PICK:
        indexes = [NAMES.index(key) for key in joint['choices'][k]]
        images[k] = assemble(pool, indexes)
        cards[k] = card(joint['scores'][k])
    for key, ids in [('wide', joint['choices']['joint_0.0']), ('reselect', trim['selected'])]:
        raw = assemble(pool, [NAMES.index(k) for k in ids])
        images[key] = decorate(raw, 'wide', cfg)
        cards[key] = card(trim['scores'][key])
        cards[key]['complete'] = trim['audit'][key]['complete']
    for key, sheet in images.items():
        save(folder / f'{key}.svg', sheet_svg(sheet, cfg, annotations=False))
    return dict(id=home.id, total=record['total'], missing=record['missing'],
                choices={k: joint['choices'][k] for k in PICK}, cards=cards)


def main():
    cfg = config.load()
    homes, _, _ = load()
    records = json.loads((OUT / 'e2-rows.json').read_text())
    joint = json.loads((OUT / 'joint.json').read_text())['rows']
    trim = json.loads((OUT / 'trim.json').read_text())['rows']
    data = []
    for h, r, j, t in zip(homes, records, joint, trim, strict=True):
        if not h.id == r['id'] == j['id'] == t['id']:
            raise ValueError('Несогласованный экспорт')
        data.append(export(h, r, (j, t), cfg))
    (ROOT / 'data.js').write_text('const houses = ' + json.dumps(data, allow_nan=False))
    (ROOT / 'index.html').write_text(Path(__file__).with_suffix('.html').read_text())
    print(len(data), 'домов', len(list(ROOT.glob('*/*.svg'))), 'листов')


if __name__ == '__main__':
    main()
