# gf#862 · Блок 7: исправленный физический судья и интервальный индекс высот

Состояние: **выполнено на всех 213 `eligible`-слотах `Teacher agent` (`outputs/gf861-v2/raw/q01..q12.json`) в 1 поток CPU (`GF37_FINAL=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1`).**  
Изменения Студии (`tools/hybrid/fresh/**`), `genfacade/` и старых результатов `outputs/gf861*` отсутствуют.

## Модули (`tools/hybrid/gf862/physics/`)

| Файл | Назначение | SHA-256 |
|---|---|---|
| `judge.mjs` | Исправленное разделение исходов: `fulfilled` (общий проект допустим), `reacted` (`≥ 10` точек приватности или `≥ 10` лк света без жертв при обоих `full`), `hasPairs`, старый `legacyPhysical`; интервальный классификатор `PASS / FAIL / QUERY`; нормировка `801 → 201`. | `c7baf24194100107674e2f3cc564fd3fc362597f13b127a1308c051ad33e885c` |
| `rays.mjs` | `streetSamples(c, count)` и `measureBedroomStreetRays(h, level, count, 201)` для `201` и `801` луча с батчингом по 256 наблюдателей (лимит Студии `views.mjs:20`) и проверкой `unknown === 0`. | `ebfbfa3902f4b516d532b9010f4b3cb9a7f12cb3235b8437bdaccc003e5a7d2f` |
| `index.mjs` | Точный обратный индекс `сосед → лучи → комнаты` поверх квадратуры `daylight.mjs` и `screen(box)` из `shade.mjs` без правки Студии; контроль уникальности ID соседей; `criticalTopForBox`, счётчик блокировщиков (`0 → 1 → 2 → 1 → 0`, без двойного вычитания), реальное инкрементальное обновление `applyHeightDelta`, `classifyIntervals` и `rankQueryNeighbours`. | `9f0077533357429c339a0274906a62ce95e73ef31fc14b677a4927a391fcfa28` |
| `svg.mjs` | Автономные SVG-иллюстрации: кривая `L(h)` с порогами, диаграмма перекрытий, сравнение `201` и `801` луча. | `4040edb5b84ecd596e7b8aae6afae54b1b053b93f1ed83cc099d4ccee5c2a339` |
| `run.mjs` | Воспроизводимый раннер для 213 `eligible`-слотов `Teacher agent`. До старта цикла записывает `manifest.json` (SHA-256 кода и входов), затем `raw.json`, `summary.json` и `svg/*.svg`. | `1eda3733dcfc227bdb555861a61c49591d4e700393e3fb805225f2dcfc895282` |
| `compare.mjs` | Независимая проверочная таблица (`compare.json`) на первом `eligible`-слоте каждого дома `q01..q12`: 4-уровневая сверка метрик с `changes.json`, покомнатный `bare/base/mid/high` (Studio с нуля vs полный обход индекса vs инкремент `applyHeightDelta`), реальная окупаемость против полного вызова Studio. Не меняет замороженные файлы. | `835414a8cf297cd432ba24bf616fdb97a80e10e81eb4b12b59eddff30d569a47` |

## Замороженные входы и выходы

- Манифест (записан до цикла измерений `2026-12-24T12:34:45.428Z`): `outputs/gf862/physics/manifest.json` — SHA-256 `8a391f3101af1d46f40bf1dcbfd5f9f5332fad1a9f579d1c8c4ba5bc7c2667d5`
  - `outputs/gf861-v2/panel.json`: `8d6cf124be6873e4b2f2467c12ba04010ff7217e1d08ed9bca79c54113e062d2`
  - `outputs/gf861-v2/changes.json`: `ecce2734a31dfdf1eba4de32240089c1dacb7332df1e9cfeed5989db0e640018`
  - Сырые `raw/q01..q12.json`: все 12 SHA-256 зафиксированы в `manifest.json`.
- Результаты:
  - `outputs/gf862/physics/raw.json` (926K): `b8172d1f0834fd0adcc0b6fb8594fb80d283fd204c6742f08f5f795d769b39f4`
  - `outputs/gf862/physics/summary.json` (8.6K): `7ba3c2b52f07182e8d2ac6bec19d48447c128c682499e573bfd6302a818dd78d`
  - `outputs/gf862/physics/compare.json`: `1a5828c9f61882528b46828b4f5376ea72e83ceab3b07b6989721aba49db6a1c`
  - `outputs/gf862/physics/svg/q04-height-curve.svg`: `3addb3a6f55e198a1d95acee6f9e4cf517e89c31c802ce96663fd735c6953cc3`
  - `outputs/gf862/physics/svg/rays-201-vs-801.svg`: `d5fc73dbbd6a7d5a79543296fcdefd0b197a9811be5f1692513562297caadbd3`
  - `outputs/gf862/physics/svg/overlap-example.svg`: `4da21057e3c824e54838c777ed25c96079d9431c3cb32847c36f1b126216b9d8`

## Итоги прогона (12 домов `q01..q12`, 213 `eligible`-слотов `Teacher agent`)

### 1. Исправленный физический судья против старых метрик

Схема `outputs/gf861-v2/changes.json` проверена на всех 12 домах: `changes[houseId].agent.physical` — булево поле (`judge.mjs` / `run.mjs` передают его корректно).

| Показатель | Домов из 12 | Состав и примечание |
|---|---|---|
| `changes[id].agent.physical` (сырой флаг) | **8** | `q02`, `q04`, `q06`, `q08`, `q09`, `q10`, `q11`, `q12` (не проверяет ни `full`, ни пороги `Δ`) |
| `v2ReportPyNoFull` (`gf861/analysis/report.py:49-55`, **без** проверки `full`) | **2** | `q06` (`dL=+44.40, dP=+31`, `L_full=false, P_full=true`), `q11` (`dL=+45.03, dP=+30`, `L_full=false, P_full=false`) |
| `legacyBothShiftsWithFull` (оба сдвига `≥ 10` **при обоих `full`**) | **0** | Закрывает ложные срабатывания `q06`/`q11`, но теряет `q04` и `q09` |
| `gf862Fulfilled` (оба физических брифа имеют `full=true`, общий проект допустим) | **4** | `q02`, `q04`, `q09`, `q12` |
| `gf862Reacted` (оба рекомендованных `full=true`, без жертв и `Δprivacy ≥ 10` или `Δlight ≥ 10` лк) | **2** | `q04` (`privacyGain = 38`, `lightGain = 0`), `q09` (`lightGain = 10.50` лк, `privacyGain = 0`) |
| `sharedProject` (один и тот же хэш проекта на обоих брифах) | **0** | — |
| `hasPairs` (портфель `≥ 2` на обоих брифах) | **7** | `q02`, `q04`, `q06`, `q09`, `q10`, `q11`, `q12` |
| Пустые рекомендации (`light` / `private`) | **4 / 3** | `light`: `q01, q03, q05, q07`; `private`: `q01, q03, q07` |

- `q06` и `q11` — ровно те **2/12**, которые засчитывались в `v2` из-за отсутствия проверки `full` в `report.py:49-55`!
- `q02`: оба `full`, но `lightGain = -27.61` лк, `privacyGain = 0` → `reacted=false`.
- `q12`: оба `full`, но `lightGain = -0.004` лк, `privacyGain = 0` → `reacted=false`.

### 2. Точность света, монотонность и контроль шага

- `maxBaseRawDiff` (сверка Студии с опубликованными `raw/qXX.json`): **`0`** лк.
- `maxStudioIndexDiff` (сверка индекса со Студией на `bare`, `base`, `+1.5 м`, `+3.0 м`): **`1.762e-12`** лк (допуск `1e-8`).
- `maxIncVsFullDiff` (`applyHeightDelta` против полного обхода `evaluateAtHeights`): **`6.821e-13`** лк, ошибок `incErrorsTotal = 0`.
- `monotoneViolations` (`bare + 1e-8 >= base >= mid >= high`): **`0`**.
- `maxFineVsBaseDiff` (`step=0.05 м` против `0.1 м`): **`2.814`** лк (`q06/light#6`: `603.578` vs `606.392`), при этом `0` переворотов `eligible`, `full`, `living>=150`, `other>=100`, `light>=250`.

| Сценарий | `eligible` | `full` | `living ≥ 150` | `other ≥ 100` | `light ≥ 250` |
|---|---:|---:|---:|---:|---:|
| `bare` (без соседей) | 213 | 194 | 213 | 213 | 202 |
| `base` (`h`) | 213 | 188 | 213 | 213 | 173 |
| `mid` (`h + 1.5 м`) | 208 | 188 | 208 | 213 | 165 |
| `high` (`h + 3.0 м`) | 175 | 155 | 181 | 207 | 106 |
| `fine` (`h`, `step=0.05 м`) | 213 | 188 | 213 | 213 | 173 |

### 3. Интервалы `[h, h + 3 м]` и `q04`

| Порог | `PASS` | `FAIL` | `QUERY` |
|---|---:|---:|---:|
| `livingMin` (`150` лк) | 181 | 0 | 32 (15.0%) |
| `otherMin` (`100` лк) | 207 | 0 | 6 (2.8%) |
| `livingBrief` (`250` лк) | 106 | 40 | 67 (31.5%) |

- Во всех **67** слотах `QUERY(livingBrief)` найден непустой `topQueryNeighbour`.
- `q04` (рекомендация `light`, слот `7`): `base = 352.36` лк → `+1.5 м = 301.34` лк → `+3.0 м = 234.31` лк (`fine = 351.77` лк); статус `livingBrief = QUERY`, главный неопределённый сосед — `B` (`uncertainWeight = 89.23` лк, `216` лучей).

### 4. Плотность уличных лучей (`201` против `801`, нормировка к `201`)

- Всего проверено **581** пара `(слот, спальня)`.
- `maxRay201Vs801Diff`: **`1.180`** луча.
- `rayBriefFlips20` (перевороты порога `≤ 20`): **`0`**.
- `rayGateFlips47` (перевороты допуска `≤ 47`): **`2`** — оба на `q12/classic` (слоты `5` и `8`, спальня `1-5`): `201` луч даёт `47` (проходит), `801` луч даёт `192` → `48.18` (не проходит).

### 5. Перекрытия и бенчмарк индекса (честные ограничения)

- `indexedRaysTotal`: **`289 576`** лучей (`119` слотов с `1` соседом, `94` слота с `2` соседями).
- **`overlappingRaysTotal`: `0`** на реальной панели `q01..q12` (соседние боксы в этих сценах не перекрываются на одном луче; `svg/overlap-example.svg` честно показывает `0`). Логика счётчика `0 → 1 → 2 → 1 → 0` без двойного вычитания подтверждена синтетическими юнит-тестами (`tests/gf862-physics-index.test.mjs`).
- Время работы по всем 213 слотам:
  - `totalBuildMs`: **`132 405.1`** мс (в среднем `621.6` мс/слот).
  - `totalIncMs`: **`44.12`** мс (в среднем `0.207` мс/слот), `totalTouchedEntries = 289 576`, `totalTransitions = 95 512`.
  - `totalFullMs` (полный обход массива индексированных лучей): **`46.07`** мс (в среднем `0.216` мс/слот).
  - `speedupIncVsFull`: **`1.044×`**, `breakEvenQueries`: **`67 937`** запросов. При 1–2 соседях выигрыш инкремента над полным обходом массива лучей минимален.

### 6. Независимая проверка точности и окупаемости против Studio с нуля (`compare.json`)

Скрипт `tools/hybrid/gf862/physics/compare.mjs` проверил первый `eligible`-слот каждого из 12 домов (`housesTested = 12`, `housesSkipped = 0`) на `bare`, `base`, `mid (+1.5 м)`, `high (+3.0 м)` с полным покомнатным сравнением Studio `daylightStudy` с нуля vs `evaluateAtHeights` vs инкремент `applyHeightDelta`:

- `globalMaxIdxDiff`: **`1.478e-12`** лк; `globalMaxIncDiff`: **`1.478e-12`** лк; `globalMaxIncVsFull`: **`6.253e-13`** лк.
- Среднее время по 12 домам:
  - построение индекса `meanBuildMs`: **`417.34`** мс;
  - **полный вызов Studio с нуля** `meanStudioCallMs`: **`323.20`** мс;
  - полный обход массива лучей индекса `meanFullScanMs`: **`0.579`** мс (**`558.2×`** быстрее Studio);
  - инкрементальное обновление `applyHeightDelta` `meanIncUpdateMs`: **`0.213`** мс (**`1515.4×`** быстрее Studio, `2.72×` быстрее обхода индекса).
- **Реальная окупаемость индекса против полного вызова Studio:** `breakEvenQueriesVsStudio = 1.29` запроса (окупается со 2-го запроса высоты; на `q03`, `q07`, `q12` — меньше 1).

| Дом | Слот | Соседи | Лучи | Постройка, мс | Studio, мс | Обход, мс | Инкремент, мс | Ускорение × | Окупаемость | `maxDiff` (idx / inc) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `q01` | `modern#7` | 2 | 1818 | 192.3 | 118.0 | 3.793 | 1.486 | 79× | 1.65 | `4.55e-13` / `4.55e-13` |
| `q02` | `light#4` | 1 | 848 | 100.6 | 74.6 | 1.561 | 0.268 | 279× | 1.35 | `6.82e-13` / `6.82e-13` |
| `q03` | `modern#7` | 1 | 290 | 114.3 | 225.2 | 0.031 | 0.019 | 11 803× | 0.51 | `1.48e-12` / `1.48e-12` |
| `q04` | `light#7` | 2 | 1282 | 142.9 | 96.2 | 0.078 | 0.064 | 1 506× | 1.49 | `7.96e-13` / `9.95e-13` |
| `q05` | `private#9` | 2 | 1388 | 295.0 | 240.1 | 0.087 | 0.062 | 3 846× | 1.23 | `5.40e-13` / `4.83e-13` |
| `q06` | `light#6` | 2 | 1054 | 198.8 | 123.5 | 0.461 | 0.068 | 1 815× | 1.61 | `3.98e-13` / `2.27e-13` |
| `q07` | `classic#3` | 1 | 2476 | 423.0 | 438.2 | 0.177 | 0.105 | 4 163× | 0.97 | `5.12e-13` / `5.40e-13` |
| `q08` | `light#9` | 2 | 1840 | 160.4 | 131.7 | 0.202 | 0.126 | 1 044× | 1.22 | `5.40e-13` / `4.26e-13` |
| `q09` | `light#4` | 2 | 3100 | 818.0 | 387.0 | 0.265 | 0.159 | 2 433× | 2.11 | `7.96e-13` / `7.96e-13` |
| `q10` | `light#4` | 1 | 1396 | 850.0 | 633.6 | 0.092 | 0.065 | 9 683× | 1.34 | `1.02e-12` / `1.02e-12` |
| `q11` | `light#3` | 1 | 1724 | 1310.6 | 982.6 | 0.109 | 0.075 | 13 120× | 1.33 | `2.84e-13` / `2.84e-13` |
| `q12` | `light#5` | 1 | 1028 | 402.4 | 427.7 | 0.093 | 0.061 | 7 026× | 0.94 | `1.36e-12` / `1.36e-12` |

## Границы доказательства

1. Модель света (`daylight.mjs`): точечный прямой вклад пасмурного неба (`outdoor=10000`, `transmission=0.7`, `step=0.1` м, контроль `0.05` м). Без прямого солнца, сезонов и многократных отражений.
2. Монотонность `L(h+) <= L(h) <= L(h-)` доказана только для фиксированной геометрии дома, фиксированных лучей/весов и вертикальных непрозрачных экструзий соседей над фиксированным основанием.
3. Интервальные гарантии `PASS / FAIL / QUERY` относятся только к рассеянному свету, а не к приватности (`street exposure` / `facing-neighbor proxy`).
4. При смене окон/декора или геометрии соседа лучи нужно перестраивать; инкрементальный индекс обновляет только высоты верха существующих соседей.

## Воспроизведение

Юнит-тесты (не требуют локальных данных `outputs/gf861-v2`):

```bash
export PATH=/root/dev/gen-facade/.venv/bin:$PATH
GF37_FINAL=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 node --test tests/gf862-physics.test.mjs tests/gf862-physics-index.test.mjs
```

Полный прогон на 213 `eligible`-слотах `gf#861 v0.2` (1 поток CPU):

```bash
set -o pipefail
export PATH=/root/dev/gen-facade/.venv/bin:$PATH
GF37_FINAL=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 nice -n 15 node tools/hybrid/gf862/physics/run.mjs 2>&1 | tee outputs/gf862/physics/run.log
```

Быстрая независимая сверка (1 слот на дом, `compare.json`, ~30 с):

```bash
export PATH=/root/dev/gen-facade/.venv/bin:$PATH
GF37_FINAL=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 nice -n 15 node tools/hybrid/gf862/physics/compare.mjs
```
