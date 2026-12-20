"""D12b. Дополнительный контроль с известным шагом генератора."""
from pathlib import Path

from tools.hybrid.fresh.bay_scores import benchmark
from tools.hybrid.fresh.generate import layout, runs, violations
from tools.hybrid.fresh.tables import export


def controls(rows):
    for width in (.9, 1.):
        result = []
        for row in rows:
            raw = list(layout(runs(row), 2.6, width))
            result.append(dict(raw=raw, boxes=[b for b in raw if not violations(row, b)]))
        yield ('rule', f'split_2.6_{width}', 0, 'post'), result


def main():
    export(benchmark(controls), Path('docs/hybrid/bay-control.tsv'))


if __name__ == '__main__':
    main()
