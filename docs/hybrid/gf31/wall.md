# Дополнительный анализ геометрии входной стены

[Проверено 21.12.2026] Анализ добавлен после просмотра сводки. Для каждой пятёрки усредняем 1 − IoU силуэтов входной стены по десяти неупорядоченным парам, затем поровну усредняем по 24 профилям. При наложении совмещаем середины нижних рёбер на высоте ноль, размеры оставляем в метрах. Берём верхнюю границу стены с фронтоном, без свеса, рамы, окон, цоколя, пристроек и сада. Два контрольных случая в скрипте — одинаковые стены и двукратная разница ширин прямоугольников.

| Режим | Случайно | Детали | Оценка | Оценка и разнообразие |
|---|---:|---:|---:|---:|
| Свободный | 0,3576 | 0,3651 | 0,3376 | 0,3729 |
| Один план | 0,0735 | 0,0690 | 0,0663 | 0,0830 |

[Проверено по CSV](wall.csv) В свободном режиме совместный отбор против отбора только по оценке увеличил среднюю разницу в 15 профилях, уменьшил в 9. На одном плане 15 увеличений, 5 уменьшений и 4 совпадения с точностью 1e-8. В эксперименте на одном плане разница формы стены может появиться из-за крыши. Сам IoU не входит в отбор, но форма зависит от признаков отбора. Этот показатель не измеряет привлекательность. Десять пар в пятёрке зависят друг от друга.

## Повтор

Для скрипта требуется Shapely из окружения проекта. Из корня репозитория запустить `python3 - tmp/gf31/site` с этим кодом на стандартном входе. Номер кандидата начинается с нуля. Последний компонент ключа объёма — верхние границы стен.

```python
import json
import statistics
import sys
from itertools import combinations
from pathlib import Path
from shapely.geometry import Polygon

def wall(top):
    half = top[-1][0] / 2
    shape = Polygon([(-half, 0), *((x - half, y) for x, y in top), (half, 0)])
    if not shape.is_valid or shape.area <= 0:
        raise ValueError(top)
    return shape

def distance(a, b):
    return 1 - a.intersection(b).area / a.union(b).area

small, large = wall([[0, 3], [6, 3]]), wall([[0, 3], [12, 3]])
assert distance(small, small) == 0 and distance(small, large) == 0.5
root = Path(sys.argv[1])
methods = ['random', 'rules', 'score', 'mmr']
print('mode,style,' + ','.join(methods))
for result in json.loads((root / 'report.json').read_text()):
    mode, style = result['mode'], result['style']
    data = json.loads((root / 'pools' / f'{mode}-{style}.json').read_text())
    faces = {r['id']: wall(json.loads(r['signature'])[-1][0]) for r in data['pool']}
    means = []
    for key in methods:
        five = [faces[i] for i in result[key]['ids']]
        assert len(five) == 5
        means.append(statistics.mean(distance(a, b) for a, b in combinations(five, 2)))
    print(mode, style, *means, sep=',')
```
