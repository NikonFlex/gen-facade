"""F18e. Повторы с двух разных листов, проверка границ после регистрации."""
import json
from itertools import combinations

from tools.hybrid.fresh.storefront import BASE, source
from tools.hybrid.fresh.storefront_match import LIMITS, Policy, solutions, source_data
from tools.hybrid.fresh.storefront_pdf import MM, STRIPS, gaps, render


def register(spans, ref, stretch):
    start, end = spans[0][0], spans[-1][1]
    left, right = ref[0][0], ref[-1][1]
    scale = (right-left)/(end-start) if stretch else 1
    offset = (right+left-scale*(end+start))/2
    return [(round(scale*a+offset, 3), round(scale*b+offset, 3)) for a, b in spans]


def discrepancy(spans, groups):
    return [round(max(abs(a-x), abs(b-y)), 3)
            for ((a, b), first), ((x, y), second)
            in combinations(zip(spans, groups, strict=True), 2) if first == second]


def tests(plan, panes):
    report = []
    for tol in LIMITS:
        choices = solutions(plan, panes, tol, Policy.REPEATED)
        errors = [discrepancy(sum(plan, []), ids) for ids in choices]
        report.append(dict(tol=tol, solutions=len(choices), residuals=errors,
                           consistent=sum(max(v, default=0) <= tol for v in errors)))
    return report


def scenario(spans, data, stretch):
    (_, upper), panes = data
    low = register(spans, upper, stretch)
    x, y = low[1]
    broken = [low[0], (x+100, y), *low[2:]]
    return dict(registered=low, reference=upper, clean=tests([low, upper], panes),
                corrupted=tests([broken, upper], panes))


def main():
    import pymupdf

    out = {}
    _, clip = STRIPS['combined']
    with pymupdf.open(source('oct.pdf')) as oct_doc, pymupdf.open(source('aug.pdf')) as aug:
        for scale in (4, 6):
            pic = render(oct_doc[0], clip, scale, True)[:, :, 0]
            spans = [(float(a)*MM['oct'], float(b)*MM['oct'])
                     for a, b in gaps(pic[::-1].T, scale, 2)]
            data = source_data(aug, scale)
            for mode in ('shift', 'stretch'):
                case = scenario(spans, data, mode == 'stretch')
                out[f'{scale}_{mode}'] = case
                print(scale, mode, [v['residuals'] for v in case['clean']],
                      [v['residuals'] for v in case['corrupted']])
    (BASE / 'repeats.json').write_text(json.dumps(out, indent=2)+'\n')


if __name__ == '__main__':
    main()
