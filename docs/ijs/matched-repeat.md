# Повтор сравнения при равной ширине

20.12.2026 · [Выводы](matched.md) · [Реестр документов](matched-files.tsv) · [Строки сравнения](matched-pairs.tsv) · [Результаты](matched-results.tsv)

## Отбор до поиска

В tmp/781/matched/protocol.md до поиска записаны условия ниже. SHA-256 исходной записи 7d8f4df04c12a1266b5e34d806cf0725984514e332dc78c04a2b1bd6239f298c. Это внутренняя запись, внешней регистрации протокола не было.

> 20.12.2026. До нового поиска. Калибровка только по исходным SDP, Banbury, Jacobson, Encompass, Theobald из room-edges.tsv. SanDiego и CentralCoast уже просмотрены, исключить. Все новые бюро только на проверку. Повторные версии, родственные планы и один каталог держать в одной группе. Никакой подгонки при добавлении бюро.
> Один прямой участок одной стены на одном этаже отдельного жилого дома, два разных прямоугольных окна одной номинальной ширины. Сравнить санузел (ванна, WC) с кухней или спальней. Для открытой кухни нужна явная привязка. Контрольные пары одной функции фиксировать на отобранных стенах, отдельно можно на других участках того же проекта. Не смешивать с витражами дверей, уступами, проёмами в других плоскостях. Отбирать независимо от высоты и знака разности. Проверять план, марку и размеры, при наличии фасад и отметки. Фиксировать ограничения. Величина для смешанной пары — высота окна санузла минус высота второго. Базы zero (равная высота, она же width на равной ширине), both, wet и wet_median из room-edges-repeat.md. Абсолютная ошибка в мм. Равный вес групп, внутри проектов, затем рядов и пар, контроль отдельно. Целевой поиск по доступным чертежам, частоту и значимость не оценивать.

[проверено] Q583–Q616 добавили 34 запроса. В извлечённых списках 293 позиции, 269 разных URL после удаления фрагментов и точных повторов. В [реестре](matched-files.tsv) 74 попытки загрузки. У 57 ответов с сигнатурой PDF без ошибки загрузки 45 получили пометки по просмотренным листам или каталогу (review), 12 оставлены для просмотра (candidate). Пометка review не гарантирует проверки всех страниц. Ещё 17 ответов включают HTML вместо документа, пустой ответ, ошибки HTTP, тайм-ауты и несовпадение имени в сертификате. Шифр 588.1 означает Q588 и вторую ссылку в списке. SHA-256 относится к сохранённым байтам, включая неполные ответы. Отсутствие файла обозначено NA. Исходные адреса и ответы сохранены локально в tmp/781/matched, где есть также журналы загрузки, вырезки и расчёты. В earlier сохранены 1294 позиции из списков Q443–Q582, сверены формулировки и числа ссылок с журналом.

[проверено] В pairs столбцы first и second задают порядок проёмов. В строках main и conflict первым идёт санузел. Для контроля отобраны отдельные пары спальня–спальня, в том числе два окна одной спальни. Это примеры проверки привязки, не сплошной перечень всех возможных комбинаций в документах. В строках с NA равенство номинальных размеров дополнительно проверялось по видам. В R1 высоты восстановлены по сочетанию спецификации и фасада. Дюйм переведён в 25,4 мм.

## Повторное чтение графики

[проверено] Страницы PDF с единицы. В таблице ниже приведены границы сопоставленных контуров на видах в пунктах PDF после поворота страницы. Ось y растёт вниз. Для проверки в PyMuPDF взять отрезки из page.get_drawings(), координаты концов умножить на page.rotation_matrix. Сравнивать одноимённые контуры на одном виде. Участки по координатам позволяют отличить край рамы от наличника. В двух MDV результат использован только для проверки равенства.

| Документ, с. | Окно | x слева и справа | y сверху и снизу |
|---|---|---|---|
| 603.1, 1 | NC1 | 585,24–600,36 | 122,88–149,76 |
| 603.1, 1 | NE1 | 644,28–659,40 | 122,88–141,48 |
| 602.4, 1 | PT99 ванной | 675,39–700,89 | 325,59–352,50 |
| 602.4, 1 | PT99 кухни | 782,97–808,47 | 325,59–352,50 |
| 615.1, 1 | PT99 кухни | 236,91–262,41 | 349,71–375,24 |
| 615.1, 1 | PT99 ванной | 344,49–369,99 | 349,71–375,24 |
| 583.1, 6 | ванная | 1651,68–1687,68 | 631,56–667,56 |
| 583.1, 6 | кухня | 1841,76–1895,76 | 631,56–685,56 |
| 592.1, 6 | ванная, левый край с двумя отрезками | 498,00 | 667,08–721,08 и 667,08–739,08 |

## Повтор расчёта по парам

[проверено] Из корня исследовательского дерева на 4c930ba с новыми таблицами, Python 3.12 и NumPy. Вход для подбора коэффициентов — [прежние окна](room-edges.tsv) с SHA-256 70baf65db42fe055bb8475cc3f711ebe16bb7e5f91083d92b3f734e50ceb51ea. Команда использует блок определений из [предыдущего опыта](room-edges-repeat.md). Она не скачивает чертежи и не воспроизводит ручную разметку. Вывод идёт во временный файл. Сценарии without исключают группу только из проверки.

```bash
mkdir -p tmp/781/matched
python3 - > tmp/781/matched/repeated.tsv <<'PY'
from pathlib import Path
import csv
from collections import defaultdict
from statistics import mean

root = Path("docs/ijs")
src = (root / "room-edges-repeat.md").read_text()
# Из ранее опубликованного расчёта нужны только определения до записи файлов.
ns = {}
exec(src[src.index("import csv"):src.index("details, scores =")], ns)
train = [p for p in ns["pairs"](ns["rows"], "height", False) if p[0] in ns["groups"]]
assert len(train) == 54
offset = {k:float(ns["estimate"](train, ns["methods"][k])[1])
          for k in ("zero", "width", "wet", "both", "wet_median")}
with (root / "matched-pairs.tsv").open() as f:
    data = list(csv.DictReader(f, delimiter="\t"))
for r in data:
    if r["height_first_mm"] != "NA":
        assert abs(float(r["delta_mm"]) - float(r["height_first_mm"]) + float(r["height_second_mm"])) < 1e-6
    else:
        assert r["basis"] == "same_type_and_view" and r["first"] == r["second"] and float(r["delta_mm"]) == 0

def score(sample, b):
    level = defaultdict(list)
    for r in sample:
        x = int(r["room_first"] == "sanitary") - int(r["room_second"] == "sanitary")
        level[r["group"], r["project"], r["wall"]].append(abs(x*b - float(r["delta_mm"])))
    for _ in range(3):
        parent = defaultdict(list)
        for key, values in level.items():
            parent[key[:-1]].append(mean(values))
        level = parent
    return mean(level[()])

main = [r for r in data if r["set"] == "main"]
scenarios = {"main":main}
for g in sorted({r["group"] for r in main}):
    scenarios[g] = [r for r in main if r["group"] == g]
    scenarios["without_"+g] = [r for r in main if r["group"] != g]
scenarios["kitchen"] = [r for r in main if r["room_second"] == "kitchen"]
scenarios["one_MDV"] = [r for r in main if r["id"] != "M5"]
scenarios["with_conflicts"] = main + [r for r in data if r["set"] == "conflict"]
scenarios["control"] = [r for r in data if r["set"] == "control"]
def line(name, n, values):
    print(name, n, *(f"{v:.3f}" for v in values), sep="\t")
print("scenario", "pairs", *offset, sep="\t")
line("prediction_sanitary_minus_other", "-", offset.values())
for name, sample in scenarios.items():
    line(name, len(sample), (score(sample, b) for b in offset.values()))
PY
diff -u docs/ijs/matched-results.tsv tmp/781/matched/repeated.tsv
```
