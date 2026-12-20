"""Таблицы исследовательских прогонов без зависимостей от моделей."""
import csv

TOL_M = 1.e-6
MIN_HEIGHT = .3


def rounded(row):
    return {k: round(v, 6) if isinstance(v, float) else v for k, v in row.items()}


def write_rows(rows, path):
    with path.open('w') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], delimiter='\t', lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def export(rows, path):
    write_rows([rounded(row) for row in rows], path)


def group_targets(rows, truth):
    groups = [
        [w for w in truth if (w["side"], w["level"]) == (r["side"], r["level"])] for r in rows
    ]
    if sum(map(len, groups)) != len(truth):
        raise ValueError("Пропущенные цели")
    return groups


def blind_and_truth(path):
    import json
    return tuple(json.loads((path / name).read_text()) for name in ('blind.json', 'truth.json'))


def save_audit(table, audit):
    import json
    table.with_suffix('.json').write_text(json.dumps(audit, indent=2)+'\n')
