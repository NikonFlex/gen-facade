"""D8. Пять двоичных изменений, размеры в мм. К цели исследования доступа нет."""
import json
from pathlib import Path

from tools.hybrid.fresh import vocab
from tools.hybrid.fresh.alternatives import CONFIG, VIEW, colored, shell

HOUSES = [(2, 1, 7800, 1700), (3, 1, 9200, 2100),
          (2, 2, 8700, 1900), (3, 2, 9800, 2250)]
STEP = 2200
FACTORS = 5
COUNT = 1 << FACTORS


def front(n, centre, code):
    w, h = (1000, 1800) if code & 4 else (1200, 1500)
    cuts = [[centre, CONFIG['door'][0], 0, CONFIG['door'][1], 'door']]
    for sign in (-1, 1):
        for i in range(1, n + 1):
            # Смещения пар компенсируются, центр площади остаётся на оси двери.
            shift = (1 if i == 1 else -1) if i <= 2 else 0
            radius = STEP*i + (250*shift if code & 1 else 0)
            x = centre + sign*radius + (140*shift if code & 2 else 0)
            cuts.append([x, w, 2400-h, h, 'window'])
    return sorted(cuts)


def regular(span, count):
    return [[round(span*i/(count+1)), 1200, 900, 1500, 'window'] for i in range(1, count+1)]


def build(index, code):
    n, floors, depth, rise = HOUSES[index]
    centre = n*STEP + 1600
    side = regular(depth, 2)
    back = regular(centre*2, 2*n)
    rows = [front(n, centre, code), side, back, side]
    if floors == 2:
        upper = [[centre+i*STEP, 1200, 900, 1500, 'window'] for i in range(-n, n+1)]
        rows.extend([upper, side, back, side])
    return dict(rows=rows, size=[centre*2, depth, 3000, rise], palette=code >> 4,
                zone=[centre, *CONFIG['zones'][(code >> 3) & 1]])


def check(house):
    cuts = house['rows'][0]
    windows = [v for v in cuts if v[-1] == vocab.WINDOW]
    if any(w*h != 1800000 or z+h != 2400 for _, w, z, h, _ in windows):
        raise ValueError('Изменилась площадь или верх окна')
    if sum(2*v[0]-house['size'][0] for v in windows):
        raise ValueError('Смещён центр площади')
    case = dict(size=house['size'], variants=[house], entry=house['size'][0]//2, mode='given')
    if colored(case, 0) != 2760000:
        raise ValueError('Изменилась площадь акцента')
    return len(shell(case, 0))


def overlap(u, v):
    x, w, z, h = u[:4]
    a, b, c, d = v[:4]
    dx = max(0, min(x+w/2, a+b/2)-max(x-w/2, a-b/2))
    area = dx*max(0, min(z+h, c+d)-max(z, c))
    return area/(w*h+b*d-area)


def pair(u, v, factor):
    if u['rows'][1:] != v['rows'][1:] or u['size'] != v['size']:
        raise ValueError('Изменились остальные ряды')
    if (u['palette'] != v['palette']) != (factor == 4) or (u['zone'] != v['zone']) != (factor == 3):
        raise ValueError('Изменилась отделка')
    a, b = u['rows'][0], v['rows'][0]
    changed = {i for x, y in zip(a, b, strict=True)
               for i, t in enumerate(x) if t != y[i]}
    if changed != ({0}, {0}, {1, 2, 3}, set(), set())[factor]:
        raise ValueError('Изменились посторонние параметры')
    # На каждом пороге возможно только диагональное соответствие.
    if any(overlap(x, y) for i, x in enumerate(a) for j, y in enumerate(b) if i != j):
        raise ValueError('Нужно сопоставление разных осей')
    return min(overlap(x, y) for x, y in zip(a, b, strict=True))


def audit():
    blocks = []
    values = [[] for _ in range(FACTORS)]
    for index in range(len(HOUSES)):
        houses = [build(index, k) for k in range(COUNT)]
        blocks.extend(map(check, houses))
        for f, column in enumerate(values):
            bit = 1 << f
            column.extend(pair(houses[k], houses[k+bit], f) for k in range(COUNT) if not k & bit)
    return dict(variants=len(blocks), parts=[min(blocks), max(blocks)],
                pairs=list(map(len, values)),
                perfect50=[sum(x >= .5 for x in col) for col in values],
                perfect75=[sum(x >= .75 for x in col) for col in values],
                min_iou=[round(min(col), 5) for col in values])


def main():
    report = audit()
    data = [[build(i, k) for k in range(COUNT)] for i in range(len(HOUSES))]
    html = Path(__file__).with_suffix('.html').read_text()
    html = html.replace('/*HOUSES*/', json.dumps(data))
    html = html.replace('/*COLORS*/', json.dumps(CONFIG['palettes']))
    dest = VIEW.parent/'handout'
    dest.mkdir(parents=True, exist_ok=True)
    (dest/'studio.html').write_text(html)
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
