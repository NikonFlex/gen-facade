"""F13. Списки целых вариантов и их оценки с привязкой к отрисованным проёмам."""
import json
from statistics import median

from tools.hybrid.fresh.compare import polygon, references
from tools.hybrid.fresh.format_scores import read
from tools.hybrid.fresh.formats import inputs
from tools.hybrid.fresh.strata_scores import load
from tools.hybrid.fresh.volume import VIEW


def card(index, path, groups, results):
    boxes = [group['variants'][i]['boxes'] for i,group in zip(path,groups,strict=True)]
    scores = {k:v['details'][index] for k,v in results.items()}
    if any(v['n'] != sum(map(len,boxes)) for v in scores.values()):
        raise ValueError('Геометрия не совпала с оценкой')
    sizes = [median(b[k] for row in boxes for b in row) for k in ('width','height')]
    return dict(sides=[[polygon(b) for b in row] for row in boxes], size=sizes, scores=scores)


def page(path):
    strata, results, cover = load(path)
    groups, _ = read(path)
    pool = json.loads((path/'shortlist.json').read_text())
    rows = json.loads((path/'blind.json').read_text())
    truth = json.loads((path/'truth.json').read_text())
    for r in rows:
        references(r,truth)
    choices = dict(cover=cover[:3], far=pool['choices']['far'][:3])
    for key, split in strata['splits'].items():
        if any(len(ids)!=1 for ids in split['medoids']):
            raise ValueError('Для показа надо разобрать ничьи и отсутствующие классы')
        choices[key] = [ids[0] for ids in split['medoids']]
    ids = sorted({i for group in choices.values() for i in group})
    cards = {i:card(i,pool['houses'][i],groups,results) for i in ids}
    bounds = {k:dict(random=v['budgets']['3']['random_best'], full=v['full'],
                     all_rows=v['all_rows']) for k,v in results.items()}
    return dict(plan=rows, cards=cards, lists=choices, bounds=bounds, total=len(truth))


if __name__ == '__main__':
    data = {directory.name: page(directory) for directory in inputs()}
    (VIEW/'shortlist.json').write_text(json.dumps(data, allow_nan=False))
