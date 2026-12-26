# Усиленная адресная проверка Блока 4 на выводах Multi (gf#862)

Отдельное детерминированное исследование после генерации (без обучения и подгонки моделей).

- Код: `tools/hybrid/gf862/core/overrides.py`
- Тесты: `tests/test_gf862_overrides.py`
- Сырой отчёт: `outputs/gf862/overrides/raw.json`
- Сводка: `outputs/gf862/overrides/summary.json`
- Манифест заморозки: `outputs/gf862/overrides/manifest.sha256` (включает все 48 файлов `outputs/gf862/raw/multi/*.json`, `exam.json`, протокол, код и хеш выбранных адресов)

## Процедура

На каждом из 48 домов `outputs/gf862/raw/multi/000.json … 047.json` (планы из `outputs/gf862/data/exam.json`) выбираются 3 реальных `full`-образца (по первому совпадению в порядке индексов):
1. `round_window`: первый `full`-образец с круглым окном (`shape == "round"`), адрес = первый `(wall, row)` по сортировке.
2. `full_span_glazing`: первый `full`-образец с настоящим витражом от опоры до опоры (`w >= 2.4 - EPS`, `x = lo + 0.15`, `x + w = hi - 0.15` в пределах `EPS`), адрес = первый `(wall, row)`.
3. `texture_spacing`: первый `full`-образец с реальным `spacing_mm == 60`, адрес = заголовок стены `(wall, wall)`. Искусственная подстановка `60 мм` **не понадобилась ни разу** (`artificial_spacing_count = 0`).

На **другой стене** (`other_wall != target_wall`) контролируемо вносится дефект композиции:
- приоритетно `head_spread` (сдвиг окна по `y` на `±0.25 м` в пределах этажа, чтобы разброс верхов превысил `0.10 м`);
- при невозможности — `corner_belt` (сдвиг `belt` на `+0.25 м`).

Фактическое распределение по 144 парам: `head_spread = 126`, `corner_belt = 18`.

## Формулы мягких штрафов из геометрии

Каждый штраф привязан к точному адресу `(kind, wall, row)`:
- `round_window`: `w * h * (1 - pi / 4)` (потеря площади относительно прямоугольного окна).
- `full_span_glazing`: `w / (span_hi - span_lo)` (доля ширины пролёта).
- `texture_spacing`: `|spacing_mm - 120| / 120` (отклонение шага реек от базового `120 мм`).
- Чужой дефект композиции (считается через `verify()`): `max(0, head - 0.10) + max(0, corner - 0.10) + max(0, axis - 0.15)`.

Активный флаг `OverrideTarget(kind, wall, row)` обнуляет **ровно одну** запись `(kind, wall, row)`. Остальные штрафы той же категории на других адресах, все штрафы других категорий и чужой дефект композиции не меняются.

## Физический барьер и `parse_text`

- Независимо от наличия или отсутствия `OverrideTarget`, `verify()` блокирует вынос окна за опору пролёта (`x = span.lo` → отказ `span_bounds`, `geo = False`).
- Для `texture_spacing` дополнительно проверяется `spacing_mm = 5.0` (`< MIN_SPACING_MM = 15.0`) — блокируется как без флага, так и с активным флагом.
- Русские команды прогнаны через `tools.hybrid.gf862.parser.rules.parse_text`:
  - `round_window`: `"Поставь круглое окно на выбранной стене"`
  - `full_span_glazing`: `"Сделай витраж во всю ширину пролёта на выбранной стене"`
  - `texture_spacing`: `"Обшивка доской шагом 60 мм на выбранной стене"`
  - Все `144/144` дали точное совпадение `overrides == [kind]` и `refusal == "none"`. Адрес `(wall, row)` при проверке задаётся явно.

## Ограничение

В текущем наборе `exam.json` у каждого дома есть как минимум 2 адреса с круглыми окнами, 2 адреса с витражами и 2 стены с `spacing_mm == 60`, поэтому `same_category_other_kept` проверен на всех `144/144` парах. Команды `parse_text` шаблонные (адрес подставляется явно); нейросетевая привязка адреса проверяется отдельно в Блоке 4.

## Замороженные SHA-256

| Файл | SHA-256 |
|---|---|
| `docs/hybrid/gf862/protocol.md` | `a2d2969dcf619fd100c039c24264dd106c1c1704bd3c7c45aad6e04ad5a2a448` |
| `tools/hybrid/gf862/core/verifier.py` | `81449e249b6eebd316efe5fd7097a85bb622ddedde3c6be0399354690f21b965` |
| `tools/hybrid/gf862/core/overrides.py` | `fd340e8ca52facdc080ba66b275f86e97e5b05accf76828b4950e3904c150f2f` |
| `tools/hybrid/gf862/parser/rules.py` | `776bb8ad4184bc60b41be24225823fd00a9a5c03d22061c45e61d0af193de4c4` |
| `tools/hybrid/gf862/parser/schema.py` | `7620601958fc164c3bc0fe3bafd5854d55fd423cd176c4d42c8f20379ee161ac` |
| `tests/test_gf862_overrides.py` | `72c0c17d63e26b4e24332d6e6dccb6b08bbd328d48460f830bf26b33fe404ad5` |
| `outputs/gf862/data/exam.json` | `2a7f43bf7e85a30b0d340575b264d42a46ac2f7a72e67369077ff17ac278fe74` |
| `<selected_addresses.json>` | `1c7e44e15e190d4af7e75e2afd7546da991ca151b857f953c7d53d15214b2853` |
| `outputs/gf862/overrides/manifest.sha256` | `a0908eaeb83c20b1e6e564c18c5faa9b3a24da41cd1bce6b01e9d9754033eb06` |
| `outputs/gf862/overrides/raw.json` | `4d4d718db357865f1710222ee5d88dab0c32bb38e2a09b7f1500f6ae22f7b8ca` |
| `outputs/gf862/overrides/summary.json` | `24e3922db595cce6d434b2ad65a035e3e9349d22665e9291be1265eb33bdacb0` |

## Итоговые цифры

| Вид | Пар | Прошло | Снят только адрес | Та же категория сохранена | Другие категории сохранены | Чужой дефект сохранён | Физика (`verify` + `5 мм`) | `parse_text` | Искусств. `60 мм` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `round_window` | 48 | 48 | 48 | 48 | 48 | 48 | 48 | 48 | 0 |
| `full_span_glazing` | 48 | 48 | 48 | 48 | 48 | 48 | 48 | 48 | 0 |
| `texture_spacing` | 48 | 48 | 48 | 48 | 48 | 48 | 48 | 48 | 0 |
| **Всего** | **144** | **144** | **144** | **144** | **144** | **144** | **144** | **144** | **0** |

## Проверки

- TDD red подтверждён (`ModuleNotFoundError` до создания `overrides.py`).
- `ruff format --check` — чисто (`2 files already formatted`).
- `ruff check` — чисто (`All checks passed!`).
- `pytest tests/test_gf862_overrides.py -v` — `6 passed in 1.55s`.
- `pytest tests/unit/test_code_rules.py -v -k 'test_gf862_overrides or core/overrides'` — `2 passed, 1222 deselected in 2.09s`.
