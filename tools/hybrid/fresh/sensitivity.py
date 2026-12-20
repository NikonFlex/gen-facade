"""Проверка вариантов F4b и оценка полностью пустых, но достижимых рядов."""
import json

from tools.hybrid.fresh.generate import DATA
from tools.hybrid.fresh.selection import score_directory


def report(path):
    result = score_directory(path, 'corrected.json')
    choices = json.loads((path / 'corrected.json').read_text())
    pool = json.loads((path / 'blind-pool.json').read_text())
    counts = [[len(v['boxes']) for v in row.values()] for row in pool]
    result['empty'] = {}
    for key, methods in choices['paths'].items():
        result['empty'][key] = {
            label: [i for i, j in enumerate(option) if not counts[i][j] and max(counts[i])]
            for label, option in methods.items()}
    (path / 'sensitivity.json').write_text(json.dumps(result, allow_nan=False))
    return result


def main():
    for path in sorted(DATA.iterdir()):
        result = report(path)
        print(path.name, 'F1, n, empty, range, shuffle mean')
        for label, variants in result['by_method'].items():
            score = variants['original']['mask50']
            controls = result['controls'][label]
            order = controls['order_']['mask50']
            print(label, round(score['f1'], 3), score['n'], result['empty'][label]['original'],
                  round(order['min'], 3), round(order['max'], 3),
                  round(controls['shuffle_']['mask50']['mean'], 3))


if __name__ == '__main__':
    main()
