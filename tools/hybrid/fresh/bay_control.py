"""D12b. Дополнительный контроль с известным шагом генератора."""
import json
from pathlib import Path

from tools.hybrid.fresh.aperture_scores import export
from tools.hybrid.fresh.bay_scores import KINDS, compare
from tools.hybrid.fresh.bays import corpus
from tools.hybrid.fresh.formats import inputs
from tools.hybrid.fresh.generate import layout, runs, violations


def controls(rows):
    for width in (.9, 1.):
        result = []
        for row in rows:
            raw = list(layout(runs(row), 2.6, width))
            result.append(dict(raw=raw, boxes=[b for b in raw if not violations(row, b)]))
        yield ('rule', f'split_2.6_{width}', 0, 'post'), result


def main():
    records = []
    for kind in KINDS:
        data = corpus(kind, 512, 783122)
        rows = [dict(length=x, edge=3., peak=3., doors=[], windows=[]) for x, _ in data]
        records.extend(compare(kind, controls(rows), [y for _, y in data], True))
    for path in inputs():
        rows = json.loads((path/'blind.json').read_text())
        choices = list(controls(rows))
        truth = json.loads((path/'truth.json').read_text())
        groups = [[o for o in truth if (o['side'], o['level']) == (r['side'], r['level'])]
                  for r in rows]
        records.extend(compare(path.name, choices, groups, False))
    export(records, Path('docs/hybrid/bay-control.tsv'))


if __name__ == '__main__':
    main()
