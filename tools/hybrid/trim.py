"""E5. Цена оформления при одинаковом количестве окон на каждой стене."""
import argparse
import json
from collections import Counter

from genfacade import config, derive, validate
from genfacade.schema import HouseTrim, Mode, Trim
from genfacade.snap import snap
from tools import dev_measure
from tools.hybrid.data import digest, labels, load
from tools.hybrid.e1 import OUT, f1
from tools.hybrid.e2 import NAMES, blind, generate, summarize
from tools.hybrid.joint import assemble


def pick_wall(stats, initial):
    n = stats[initial][0]
    return max((i for i, (windows, _) in enumerate(stats) if windows == n),
               key=lambda i: (stats[i][1], i == initial))


def coverage(wall):
    flags = derive.flags(wall.elements)
    windows = [e for e in wall.elements if e.cls == 'window']
    full = sum({Trim.CASING, Trim.SHUTTERS} <= flags.get(w.id, set()) for w in windows)
    return len(windows), full


def decorate(sheet, profile, cfg):
    result = sheet.model_copy(deep=True)
    result.spec.trim = HouseTrim(casing=profile, shutters='panel')
    for f in result.facades:
        marks = {w.id: {Trim.CASING, Trim.SHUTTERS} for w in f.elements if w.cls == 'window'}
        ctx = derive.Wall(result.spec, f.side.length_m, cfg.derive, f.side.index)
        f.elements = derive.place(f.elements, marks, ctx)
    if labels(sheet, False) != labels(result, False):
        raise ValueError('Оформление изменило проёмы')
    return result


def reselection(pool, ids):
    new = []
    for i, k in enumerate(ids):
        candidates = [coverage(s.facades[i]) for s in pool]
        new.append(pick_wall(candidates, k))
    return new


def variants(pool, ids, cfg):
    base = assemble(pool, ids)
    snapped = snap(base.model_copy(deep=True), cfg.checks)
    profiles = [decorate(v, 'wide', cfg) for v in pool]
    changed = reselection(profiles, ids)
    options = dict(base=base, snap=snapped, wide=assemble(profiles, ids),
                   flat=decorate(base, 'flat', cfg), reselect=assemble(profiles, changed))
    return options, changed


def audit(sheet, checks):
    details = Counter(e.cls.value for f in sheet.facades for e in f.elements)
    failures = validate.errors(validate.validate(sheet, checks))
    return dict(details=details, complete=sum(coverage(f)[1] for f in sheet.facades),
                errors=Counter(v.rule.value for v in failures))


def evaluate(home, row, cfg, method):
    walls, plan = blind(home.sheet, cfg)
    task = dev_measure.task(walls, Mode.BLIND)
    pool = [generate(plan, k) for k in NAMES]
    ids = [NAMES.index(k) for k in row['choices'][method]]
    options, changed = variants(pool, ids, cfg)
    results = {k: dev_measure.score(home.sheet, s, task) for k, s in options.items()}
    if results['base'] != row['scores'][method]:
        raise ValueError('Не совпал контроль E4')
    coords = {k: {str(key): v for key, v in labels(s, False).items()} for k, s in options.items()}
    return dict(id=home.id, scores=results, missing=row['missing'],
                audit={k: audit(s, cfg.checks) for k, s in options.items()},
                changed=sum(i != j for i, j in zip(ids, changed, strict=True)),
                selected=[NAMES[i] for i in changed], coords=coords)


def report(records, k):
    stat = summarize(records, k)
    tp, fp, fn = stat['counts']
    stat['wall_f1'] = f1((tp, fp, fn - sum(r['missing'] for r in records)))
    audit_rows = [r['audit'][k] for r in records]
    stat['complete'] = sum(a['complete'] for a in audit_rows)
    stat['fully_dressed'] = sum(a['complete'] == a['details']['window'] > 0 for a in audit_rows)
    stat['internal_pass'] = sum(not a['errors'] for a in audit_rows)
    stat['moved_homes'] = sum(r['coords']['base'] != r['coords'][k] for r in records)
    for field in ['errors', 'details']:
        stat[field] = sum((a[field] for a in audit_rows), Counter())
    return stat


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--method', choices=['joint_0.0', 'sat_0.0'], default='joint_0.0')
    method = parser.parse_args().method
    homes, _, hashes = load()
    if json.loads((OUT / 'e2.json').read_text())['hashes'] != hashes:
        raise ValueError('Изменились условия E2')
    cfg = config.load()
    joint = json.loads((OUT / 'joint.json').read_text())['rows']
    if [r['id'] for r in joint] != [h.id for h in homes]:
        raise ValueError('Состав домов не совпал')
    records = [evaluate(h, r, cfg, method) for h, r in zip(homes, joint, strict=True)]
    stats = {k: report(records, k) for k in records[0]['scores']}
    name = 'trim.json' if method == 'joint_0.0' else 'trim-sat.json'
    result = dict(stats=stats, rows=records, method=method, e2=digest(OUT / 'e2.json'))
    (OUT / name).write_text(json.dumps(result))
    print(stats)


if __name__ == '__main__':
    main()
