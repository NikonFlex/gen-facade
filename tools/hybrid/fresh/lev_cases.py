"""F5. Готовим отдельные входы по размерным цепям, не передаём генератору ведомости."""
import json

from tools.hybrid.fresh.cases import separate
from tools.hybrid.fresh.hip import HEIGHT
from tools.hybrid.fresh.lev import DIR, LAYOUT, SHA, TOTALS

CASES = DIR / 'cases'


def prepare(number, obs, glazed):
    rows = [dict(level=0, side=side, length=TOTALS[number][axis] / 1000, pitch=HEIGHT,
                 edge=HEIGHT, peak=HEIGHT) for side, axis, *_ in LAYOUT[number]]
    openings = []
    for key, o in obs['openings'].items():
        role = 'window' if key.startswith('W') else 'door'
        width = o['gap'] if o['gap'] is not None else o['unit'][0]
        openings.append(dict(id=key, side=o['side'], level=0, offset=o['centre'] / 1000,
                             kind='glazed_door' if key in ('D02', 'D102') else role,
                             width=width / 1000, sill=(o['sill'] or 0) / 1000,
                             height=o['unit'][1] / 1000))
    return separate(rows, openings, glazed)


def main():
    data = json.loads((DIR / 'observations.json').read_text())
    for number in LAYOUT:
        obs = data[str(number)]
        if obs['sha256'] != SHA[number]:
            raise ValueError('Не совпала редакция')
        for glazed in (False, True):
            directory = CASES / (f'lev{number}' + ('-glazed' if glazed else ''))
            directory.mkdir(exist_ok=True, parents=True)
            for name, items in prepare(number, obs, glazed).items():
                text = json.dumps(items, allow_nan=False, indent=2)
                (directory / f'{name}.json').write_text(text)


if __name__ == '__main__':
    main()
