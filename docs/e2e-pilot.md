# Сквозной мини-эксперимент (Шаг 1 → Шаг 6) и слепой пакет IAA

Документ закрывает задачу `gf#732`:
1. сквозной мини-тест `SVG-план GenPlan + свободный русский текст → Шаг 1 → Шаг 2 → Шаг 4 → Шаг 6` на **17 независимых входах** вне шаблонов `native_corpus.py` и вне эталонов `markup/` (`split=test`);
2. слепой пакет независимой ручной переразметки (IAA) на **18 стратифицированных домах** из тестовой выборки `markup/` (`tools/iaa_pack.py`).

---

## 1. Набор независимых входов (17 пар)

Манифест зафиксирован в [tools/e2e_pilot_cases.toml](../tools/e2e_pilot_cases.toml).

- **Планы (17 шт.):** 15 пресетов `tests/fixtures/presets/01_compact_8x7.svg` … `15_cross_villa_13x13.svg`, плюс `tests/fixtures/simple_house.svg` и `tests/fixtures/contours/annex_house.svg`. Ни один план не вырезан из фасадов `markup/` (`split=test`): это самостоятельные SVG-планы формата `GenPlan` (прямоугольные, Г-, П-, Т-образные, с эркером, ступенчатые, с нишей крыльца, крестообразная вилла и дом с пристройкой; от 4 до 12 сторон и от 5 до 12 проёмов плана).
- **Тексты (17 шт.):** свободные описания на русском языке, написанные вручную вне шаблонов `genfacade/train/native_corpus.py` (разговорные формулировки, разные стили, материалы, цвета, типы крыш, 1–3 этажа, трубы, слуховые окна, фронтон над входом, отрицания «без водостока / без ставен / без наличников»).

---

## 2. Результаты сквозного прогона на CPU (базовый замер)

Команда `[проверено 2026-12-17]`:

```bash
python3 -m tools.e2e_pilot --out outputs/e2e-pilot-cpu --mode with_openings
```

- **Конфигурация запуска:** Шаг 1 — `stub` (на VPS-хосте нет GPU/`torch`), Шаг 2 — реальный `genfacade/plan/preprocess.py`, Шаг 3 — `unfold`, Шаг 4 — детерминированный CPU-фоллбэк `genplan-rule-cpu` (`baselines.genplan`), Шаг 5 — `snap + validate`, Шаг 6 — `sheet_svg + sheet.json + preview.png`, оценка — **`FacadeBench 0.2.1`**.
- **Сводка:** успешных прогонов **17/17** (отказов 0), **`FacadeBench 0.2.1` PASS: 8/17**.
  - Прямоугольные планы (`e2e-01..04`, `e2e-16`): **5/5 PASS** (0 ошибок валидатора).
  - Одноэтажные непрямоугольные планы (`e2e-08`, `e2e-11`, `e2e-14`): **3/3 PASS** (0 ошибок валидатора).
  - Многоэтажные непрямоугольные (ступенчатые) планы (`e2e-05..07`, `e2e-09..10`, `e2e-12..13`, `e2e-15`, `e2e-17`): **0/9 PASS** (`wall_bounds`, `zone_geometry`).

| Кейс | План | Контур | Сторон / проёмов | Этажи / крыша / стиль | Валидатор (err/warn) | FacadeBench 0.2.1 | Время, с |
|---|---|---|---:|---|---|---|---:|
| `e2e-01` | `01_compact_8x7.svg` | прямоугольник 8×7 м | 4 / 5 | 1F / `gable` / `modern` | 0 / 0 | PASS | 4.26 |
| `e2e-02` | `02_wide_14x8.svg` | широкий прямоугольник 14×8 м | 4 / 9 | 1F / `hip` / `modern` | 0 / 0 | PASS | 6.26 |
| `e2e-03` | `03_square_10x10.svg` | квадрат 10×10 м | 4 / 9 | 2F / `hip` / `classic` | 0 / 0 | PASS | 5.72 |
| `e2e-04` | `04_barnhouse_15x7.svg` | вытянутый прямоугольник 15×7 м | 4 / 7 | 1F / `gable` / `modern` | 0 / 0 | PASS | 4.50 |
| `e2e-05` | `05_L_classic_12x10.svg` | Г-образный 12×10 м | 6 / 9 | 2F / `gable` / `scandinavian` | 3 / 0 | FAIL (`wall_bounds`, `zone_geometry`) | 14.53 |
| `e2e-06` | `06_L_large_14x11.svg` | крупный Г-образный 14×11 м | 6 / 10 | 2F / `gable` / `chalet` | 4 / 0 | FAIL (`wall_bounds`, `zone_geometry`) | 16.98 |
| `e2e-07` | `07_L_mirror_11x9.svg` | зеркальный Г-образный 11×9 м | 6 / 9 | 2F / `flat` / `modern` | 3 / 0 | FAIL (`wall_bounds`, `zone_geometry`) | 12.41 |
| `e2e-08` | `08_U_courtyard_14x10.svg` | П-образный с двориком 14×10 м | 8 / 12 | 1F / `hip` / `mediterranean` | 0 / 0 | PASS | 29.95 |
| `e2e-09` | `09_U_wide_16x10.svg` | широкий П-образный 16×10 м | 8 / 12 | 2F / `hip` / `english` | 6 / 0 | FAIL (`wall_bounds`, `zone_geometry`) | 16.31 |
| `e2e-10` | `10_T_manor_14x11.svg` | Т-образная усадьба 14×11 м | 8 / 10 | 2F / `gable` / `russian_timber` | 3 / 0 | FAIL (`wall_bounds`, `zone_geometry`) | 12.55 |
| `e2e-11` | `11_T_compact_11x9.svg` | компактный Т-образный 11×9 м | 8 / 8 | 1F / `gable` / `american` | 0 / 0 | PASS | 14.55 |
| `e2e-12` | `12_bay_front_11x9.svg` | с эркером 11×9 м | 8 / 6 | 2F / `hip` / `prairie` | 1 / 0 | FAIL (`wall_bounds`, `zone_geometry`) | 15.31 |
| `e2e-13` | `13_stepped_12x9.svg` | ступенчатый 12×9 м | 8 / 6 | 2F / `shed` / `modern` | 1 / 0 | FAIL (`wall_bounds`, `zone_geometry`) | 10.06 |
| `e2e-14` | `14_porch_recess_12x9.svg` | с нишей крыльца 12×9 м | 8 / 10 | 1F / `gable` / `craftsman` | 0 / 0 | PASS | 24.78 |
| `e2e-15` | `15_cross_villa_13x13.svg` | крестообразная вилла 13×13 м | 12 / 12 | 3F / `hip` / `classic` | 5 / 0 | FAIL (`wall_bounds`, `zone_geometry`) | 19.87 |
| `e2e-16` | `simple_house.svg` | прямоугольник 10×8 м | 4 / 5 | 1F / `gable` / `russian` | 0 / 0 | PASS | 6.14 |
| `e2e-17` | `annex_house.svg` | дом с пристройкой | 8 / 8 | 2F / `gable` / `modern` | 1 / 0 | FAIL (`wall_bounds`, `zone_geometry`) | 11.94 |

---

## 3. Визуальная проверка листов (глазами по `preview.png`)

Осмотрены рендеры `outputs/e2e-pilot-cpu/{e2e-01,e2e-05,e2e-08,e2e-09,e2e-13,e2e-16}/preview.png`:

1. **Реальные дефекты словарного стаба Шага 1 на свободном русском тексте:**
   - `e2e-01`: в фразе *«из светлой штукатурки под тёмно-серой двускатной крышей»* стаб привязал *«тёмно-серой»* к основным стенам (вышли тёмно-графитовые стены со светлой кровлей), потому что эвристика `reach = 3` не разбирает предложную структуру.
   - `e2e-08`: фраза *«два этажа»* (без предлога *«в два этажа»* и без *«двухэтажный»*) не попала в словарь `floors_words` — стаб выставил 1 этаж вместо 2.
   - `e2e-04`: слово *«Современный»* встретилось раньше *«барнхаус»*, поэтому стаб выставил `style = modern` вместо `barnhouse`.
2. **Артефакт CPU-правила `baselines.genplan` на ступенчатых планах:**
   - `e2e-05`, `e2e-09`, `e2e-13`: `baselines.genplan` строит основную зону отделки до `spec.eaves_m` главного объёма и ставит окна 2-го этажа на одноэтажных крыльях — окна режут скат кровли крыла. Это и даёт все 9 отказов `wall_bounds` + `zone_geometry`. В полноценном GPU-прогоне `pipeline.generate` вызывает `_layout_parts` + `GPT-10.8M + Страж`, раскладывая части дома по их реальной этажности.
3. **Успешные листы (`e2e-08`, `e2e-16`):**
   - `e2e-16` (русский сруб из бревна с шоколадной двускатной крышей и кирпичной трубой) и `e2e-08` (песочная штукатурка + терракотовая вальмовая черепица + водостоки на П-образном контуре) отрисованы чисто, оси и отметки сходятся на углах.

---

## 4. Воспроизводимый GPU-прогон на `home-3060` (`Qwen3-4B` QLoRA + `GPT-10.8M + Страж`)

Для полного нейросетевого сквозного замера (без платных API) в [.github/workflows/gpu.yml](../.github/workflows/gpu.yml) добавлена джоба **`e2e_pilot`** на домашнем раннере `home-3060`:

- скачивает релизные веса `models-v1.0` (`tools/download_models.py`: `data/models/step1-lora-v3` и `data/models/layout/model.pt`);
- задаёт `GENFACADE_STEP1_ADAPTER` (Шаг 1: `Qwen3-4B-Instruct-2507` QLoRA v3) и `[layout] checkpoint` (Шаг 4: `GPT-10.8M + Страж`);
- запускает `python -m tools.e2e_pilot --config cfg --mode with_openings --out "$OUT/e2e-pilot"` и выгружает артефакт `e2e-pilot-<run_id>` (все `06_sheet.svg`, `preview.png`, `summary.json`, `report.md`).

> **Статус GPU-запуска `[проверено 2026-12-18]`:** выполнен на `home-3060` (RTX 3060 12 ГБ), прогон [50242614617](https://github.com/NikonFlex/gen-facade/actions/runs/50242614617) (артефакт `e2e-pilot-50242614617`, режим `with_openings`, Шаг 1 — `qlora-v3`, Шаг 4 — `data/models/layout/model.pt` + Страж).

### Результаты GPU-прогона (`home-3060`, `Qwen3-4B` QLoRA v3 + `GPT-10.8M + Страж`)

- **Сводка:** успешных прогонов **16/17 (94,1 %)**, отказов **1/17** (`e2e-05`: Шаг 1 выдал `неизвестный козырёк: fronton`, `model_no_answer`), **`FacadeBench 0.2.1` PASS: 16/17 (94,1 %)** — у всех 16 собранных листов `0 / 0` ошибок валидатора (против **8/17** на CPU-фоллбэке `stub + baselines.genplan`).
- **Непрямоугольные многоэтажные планы:** 8/9 PASS (1 отказ Шага 1 на `e2e-05`; все 8 дошедших до Шага 4 — включая Г-, П-, Т-образные, с эркером, ступенчатые, 3-этажную крестообразную виллу на 12 сторон и дом с пристройкой — прошли `FacadeBench 0.2.1` без ошибок геометрии).
- **Сравнение Шага 1 со стабом:** `qlora-v3` исправила ошибки стаба на `e2e-04` (`barnhouse` вместо `modern`) и `e2e-08` (`2F` вместо `1F`); медиана времени после прогрева весов (`e2e-02..e2e-17`) — **26,3 с/дом** (`e2e-01`: 209,65 с включает загрузку `Qwen3-4B` NF4).

| Кейс | План | Контур | Сторон / проёмов | Этажи / крыша / стиль | Валидатор (err/warn) | FacadeBench 0.2.1 | Время, с |
|---|---|---|---:|---|---|---|---:|
| `e2e-01` | `01_compact_8x7.svg` | прямоугольник 8×7 м | 4 / 5 | 1F / `gable` / `russian` | 0 / 0 | PASS | 209.65 |
| `e2e-02` | `02_wide_14x8.svg` | широкий прямоугольник 14×8 м | 4 / 9 | 1F / `hip` / `classic` | 0 / 0 | PASS | 24.05 |
| `e2e-03` | `03_square_10x10.svg` | квадрат 10×10 м | 4 / 9 | 2F / `shed` / `classic` | 0 / 0 | PASS | 25.67 |
| `e2e-04` | `04_barnhouse_15x7.svg` | вытянутый прямоугольник 15×7 м | 4 / 7 | 1F / `gable` / `barnhouse` | 0 / 0 | PASS | 17.47 |
| `e2e-05` | `05_L_classic_12x10.svg` | Г-образный 12×10 м | — | — | — | REFUSAL | 23.23 |
| `e2e-06` | `06_L_large_14x11.svg` | крупный Г-образный 14×11 м | 6 / 10 | 2F / `flat` / `chalet` | 0 / 0 | PASS | 25.80 |
| `e2e-07` | `07_L_mirror_11x9.svg` | зеркальный Г-образный 11×9 м | 6 / 9 | 2F / `flat` / `modern` | 0 / 0 | PASS | 25.99 |
| `e2e-08` | `08_U_courtyard_14x10.svg` | П-образный с двориком 14×10 м | 8 / 12 | 2F / `mansard` / `mediterranean` | 0 / 0 | PASS | 29.22 |
| `e2e-09` | `09_U_wide_16x10.svg` | широкий П-образный 16×10 м | 8 / 12 | 2F / `flat` / `english` | 0 / 0 | PASS | 28.19 |
| `e2e-10` | `10_T_manor_14x11.svg` | Т-образная усадьба 14×11 м | 8 / 10 | 2F / `shed` / `russian_timber` | 0 / 0 | PASS | 27.78 |
| `e2e-11` | `11_T_compact_11x9.svg` | компактный Т-образный 11×9 м | 8 / 8 | 1F / `gable` / `american` | 0 / 0 | PASS | 26.69 |
| `e2e-12` | `12_bay_front_11x9.svg` | с эркером 11×9 м | 8 / 6 | 2F / `hip` / `prairie` | 0 / 0 | PASS | 27.23 |
| `e2e-13` | `13_stepped_12x9.svg` | ступенчатый 12×9 м | 8 / 6 | 2F / `shed` / `modern` | 0 / 0 | PASS | 18.54 |
| `e2e-14` | `14_porch_recess_12x9.svg` | с нишей крыльца 12×9 м | 8 / 10 | 1F / `flat` / `craftsman` | 0 / 0 | PASS | 28.65 |
| `e2e-15` | `15_cross_villa_13x13.svg` | крестообразная вилла 13×13 м | 12 / 12 | 3F / `hip` / `classic` | 0 / 0 | PASS | 30.06 |
| `e2e-16` | `simple_house.svg` | прямоугольник 10×8 м | 4 / 5 | 1F / `gable` / `russian_timber` | 0 / 0 | PASS | 14.51 |
| `e2e-17` | `annex_house.svg` | дом с пристройкой | 8 / 8 | 2F / `gable` / `american` | 0 / 0 | PASS | 29.72 |

---

## 5. Слепой пакет независимой переразметки (IAA, `tools/iaa_pack.py`)

Для закрытия вопроса о согласии разметки (тестовая часть `markup/` размечалась AI-assisted с проверкой одним автором) реализован скрипт [tools/iaa_pack.py](../tools/iaa_pack.py):

- **Стратифицированный детерминированный отбор (`--count 18 --seed 42`):** 18 домов из 64 в `markup/` (`split=test`) пропорционально источникам и с покрытием всех страт `(floors, roof_kind)`:
  - `freefarmhouse` (8): `ffh-april`, `ffh-delaware`, `ffh-eastern`, `ffh-mae`, `ffh-marilyn`, `ffh-penny-sylvia`, `ffh-schoolhouse`, `ffh-shotgun-14x32`;
  - `solar-decathlon` (6): `sd-alabama-2017`, `sd-ghent-2011`, `sd-maryland-2017`, `sd-mass-2011`, `sd-nz-2011`, `sd-va-2011`;
  - `stroim` (4): `st-38396`, `st-52299`, `st-54544`, `st-54963`.
- **Слепой экспорт без утечек эталона:**
  ```bash
  python3 tools/iaa_pack.py export --out outputs/iaa-pack --count 18 --seed 42
  ```
  Копирует только чистые PDF (`drawings/IAA-01_….pdf`), создаёт пустые шаблоны `templates/<id>.toml` (без эталонных координат, без типа крыши/этажности и без комментариев Sonnet), `README.md` и `manifest.json`.
- **Подсчёт согласия после независимой разметки:**
  ```bash
  python3 tools/iaa_pack.py score --ref markup --ann <папка_второй_разметки> -o docs/iaa-report.md
  ```
  Считает жадное сопоставление проёмов по классам и `IoU >= 0.5` (`precision`, `recall`, `F1`, `mean IoU`) и каппу Коэна $\kappa$ + долю точных совпадений по этажности (`floors`) и типу крыши (`roof_kind`). Покрыто юнит-тестами в [tests/unit/test_iaa_pack.py](../tests/unit/test_iaa_pack.py).
