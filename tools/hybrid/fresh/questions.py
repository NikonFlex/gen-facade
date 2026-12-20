"""F6b. Фиксированный набор осей и дерево вопросов для конечного каталога отметок."""
import json
from collections import defaultdict
from functools import cache
from itertools import combinations

import numpy as np

from tools.hybrid.fresh.identify import pair_data
from tools.hybrid.fresh.twins import DIR
from tools.hybrid.fresh.volume import VIEW


def distinct_columns(versions):
    # Две оси эквивалентны, если разделяют одни и те же пары вариантов.
    _, splits = pair_data(versions)
    columns = {}
    for i, vector in enumerate(splits.T):
        columns.setdefault(tuple(vector), i)
    return list(columns.values()), splits


def minimum_set(indices, splits):
    for size in range(len(indices) + 1):
        for subset in combinations(indices, size):
            if splits[:, subset].any(axis=1).all():
                return list(subset)
    raise ValueError('В каталоге совпадающие ответы')


def decision_tree(versions, indices):
    @cache
    def visit(cases):
        if len(cases) == 1:
            return 0, dict(case=cases[0])
        best = len(versions) + 1
        node = None
        for i in indices:
            parts = defaultdict(list)
            for k in cases:
                parts[tuple(versions[k, i].tolist())].append(k)
            if len(parts) == 1:
                continue
            groups = {v: visit(tuple(keys)) for v, keys in parts.items()}
            depth = 1 + max(child[0] for child in groups.values())
            if depth < best:
                paths = [dict(value=list(v), next=child[1]) for v, child in groups.items()]
                best, node = depth, dict(index=i, paths=paths)
        return best, node

    return visit(tuple(range(len(versions))))


def replay(tree, answers):
    seen = set()
    while 'case' not in tree:
        i = tree['index']
        if i in seen:
            raise ValueError('Повтор вопроса')
        seen.add(i)
        matches = [p['next'] for p in tree['paths'] if p['value'] == answers[i].tolist()]
        if len(matches) != 1:
            raise ValueError('Ответ вне каталога или неоднозначен')
        tree = matches[0]
    return tree['case'], len(seen)


def resolve(versions):
    indices, splits = distinct_columns(versions)
    fixed = minimum_set(indices, splits)
    depth, tree = decision_tree(versions, indices)
    reached = [replay(tree, row) for row in versions]
    if [k for k, _ in reached] != list(range(len(versions))) or max(n for _, n in reached) != depth:
        raise ValueError('Дерево не прошло проверку')
    return dict(fixed=fixed, depth=depth, tree=tree, paths=[n for _, n in reached])


def compact(report):
    results = json.loads((DIR / 'results.json').read_text())
    counts = {}
    for method in results[0]['choices']:
        scores = [v[method] for r in results for v in r['stats'].values()]
        wins = sum(r['win'] for r in scores)
        losses = sum(r['loss'] for r in scores)
        counts[method] = dict(win=wins, neutral=len(scores) - wins - losses, loss=losses)
    plans = [dict(r['limits'], plan=i, fixed=len(q['fixed']), adaptive=q['depth'])
             for i, (r, q) in enumerate(zip(results, report, strict=True))]
    data = dict(counts=counts, plans=plans)
    (DIR / 'summary.json').write_text(json.dumps(data, indent=2, allow_nan=False) + '\n')


def main():
    report, example = [], None
    for i in range(24):
        answers = json.loads((DIR / f'answers-{i:02}.json').read_text())
        result = resolve(np.asarray(list(answers.values())))
        report.append(result)
        if i == 0:
            rows = json.loads((DIR / 'plan-00.json').read_text())
            example = dict(rows=rows, answers=answers, solution=result)
    compact(report)
    (DIR / 'questions.json').write_text(json.dumps(report, allow_nan=False))
    (VIEW / 'questions.json').write_text(json.dumps(example, allow_nan=False))
    print(len(report), sorted({(len(r['fixed']), r['depth']) for r in report}))
    print(report[0])


if __name__ == '__main__':
    main()
