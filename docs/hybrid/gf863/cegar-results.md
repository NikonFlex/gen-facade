# gf#863 · Блок 4: Результаты `CEGAR-Inpainting` на `219` естественных отказах `48 ResPlan/val`

Зафиксированный протокол [cegar.md](cegar.md) **не изменялся** после снятия `outputs/gf863/cegar/code_and_inputs.sha256` (`SHA-256: 105d128a242c8c90e1acdcccb2df7f4201ce09b795d9235c8d4c5e612fb1b68c`).

## 1. Paper-trail: технический запуск на `exam.json` (4 отказа) и исправление пути на `resval.json` (219 отказов)

- Первая версия `tools/hybrid/gf863/cegar/run.py` (`SHA-256: c1fc15a5e8aaabb89041e1edabcb6ddce206ebf758d78ac6863a6e2162e48332`) ошибочно прочитала `outputs/gf862/data/exam.json` + `outputs/gf862/raw/natural/` (всего `4` естественных отказа). Полный вывод этого технического прогона сохранён в `outputs/gf863/cegar/initial/exam_4attempts_eval.log` (вместе с `code_and_inputs_pre_run_fix.sha256` и `initial.sha256`; старые `raw.json`/`summary.json` этого запуска на 4 отказах были перезаписаны повторным запуском на `resval.json`).
- В `run.py` изменены **ровно 2 строки пути**: `data/exam.json → data/resval.json` и `raw/natural → extra/natural`. Родительские драфты `extra/natural` проверены против `outputs/gf862/raw/before/` (`0/48` расхождений).
- **Модель `cegar_model.pt` (`0a509c32…`) и `train_manifest.json` (`bf6dd931…`) НЕ переобучались и НЕ изменялись** — обучены один раз строго на `train`-пуле (`414` естественных пар `ResPlan/train` из `gf862/raw/adapt` + `960` синтетических пар `base/train`, итого **`1374`** пары, 16 эпох, `loss: 1.07629 → 0.37353`, `145.29 с` на 1 потоке CPU, `0` обращений к `ResPlan/val` и `Split.TEST`).

## 2. Проверка идентичности `blind` vs `gf#862` (`extra/natural/cause`)

- `houses_checked = 48`, `attempts = 219`, `blind_raw_full = 109`, `accepted_recovered = 109`, `duplicates = 0`, `mismatches = 0` (`exact_match = true`).
- `budget = 1238`, `otherWalls = 2155`, `otherAxes = 4704`, `changedWalls = 0`, `changedAxes = 0`, `unmaskedEdits = 0`, `frozenChanges = 0`, `triple = 47/48` — полное совпадение с `outputs/gf862/extra/summary.json`.

## 3. Основные результаты (1 попытка на отказ, 48 домов, 1 поток CPU)

| Ветвь | `raw_repaired` | `accepted_recovered` | `duplicates` | `full` (`Σ / 8`) | `pair` / `triple` | `cw / ca / unmasked` | Время |
|---|---:|---:|---:|---:|---:|---|---:|
| **`blind`** (`multi.pt`) | **`109/219`** (`49.8%`) | **`109/219`** (`49.8%`) | `0` | `34.25` | `48 / 47` | `0 / 0 / 0` | `5.24 с` |
| **`logit_bias`** (`multi.pt`, 0 обуч.) | **`127/219`** (`58.0%`) | **`126/219`** (`57.5%`) | `1` | `36.375` | `48 / 47` | `0 / 0 / 0` | `6.69 с` |
| **`trained_cegar`** (`cegar_model.pt`) | **`148/219`** (`67.6%`) | **`148/219`** (`67.6%`) | `0` | `39.125` | `48 / 47` | `0 / 0 / 0` | `5.45 с` |
| **`trained_zero_ablation`** (те же веса, `cvec=0`) | **`152/219`** (`69.4%`) | **`152/219`** (`69.4%`) | `0` | `39.625` | `48 / 47` | `0 / 0 / 0` | `5.28 с` |

*Норма обученного адаптера `cegar_proj.weight`: `L2 = 1.8081`, `max|w| = 0.2136` (адаптер реально обновился, но не улучшил обобщение на `ResPlan/val`).*

## 4. Парный bootstrap (`10 000`, `numpy.random.default_rng(863)`, по всем 48 домам)

| Сравнение | `accepted_repair_rate_ratio` (`Σnum / Σden`) [95% CI] | `accepted_recovered` / дом [95% CI] | `W / L / T` | `sign p` | Вердикт |
|---|---:|---:|---:|---:|---|
| **`logit_bias − blind`** | **`1.1560`** **`[1.0611, 1.2768]`** | `+0.3542` `[+0.1458, +0.6042]` | `14 / 2 / 32` | `0.0042` | **H1 ПОДТВЕРЖДЕНА** |
| **`trained_cegar − blind`** | **`1.3578`** **`[1.1789, 1.5577]`** | `+0.8125` `[+0.4167, +1.2083]` | `25 / 6 / 17` | `0.00088` | **H2 vs blind ПОДТВЕРЖДЕНА** |
| **`trained_cegar − trained_zero_ablation`** | **`0.9737`** **`[0.9474, 0.9939]`** | `-0.0833` `[-0.1667, -0.0208]` | `0 / 4 / 44` | `0.125` | **H3 ОПРОВЕРГНУТА** |
| `trained_cegar − logit_bias` | `1.1746` `[1.0296, 1.3308]` | `+0.4583` `[+0.0833, +0.8542]` | `19 / 10 / 19` | `0.136` | *победа над `logit_bias` идёт от дообучения, не от вектора* |

Все `valid_boot = 10 000/10 000`. Потерь троек нет (`47 → 47` во всех ветвях).

## 5. Честные научные выводы

1. **Направленный сдвиг логитов без обучения (`logit_bias`) работает:** на замороженных весах `multi.pt` с нулевой утечкой и нулевым изменением чужих стен/осей даёт **`109 → 126/219`** принятых исправлений (ratio **`1.156`**, 95% CI **`[1.061, 1.277]`**, `14/2/32`, `p = 0.0042`).
2. **В обученной ветви польза 14-канального адаптера контрпримера НЕ доказана (опровергнута H3):** при отключении вектора контрпримера (`trained_zero_ablation`) те же обученные веса дают **`152/219` против `148/219`** у `trained_cegar` (`0/4/44`, ratio **`0.9737`**, CI **`[0.9474, 0.9939]`**). Весь скачок `109 → 152/219` обеспечен именно **inpainting-дообучением** на `ResPlan/train + base/train`, а не поданным вектором `cegar_proj`.

## 6. Артефакты и проверка

- `outputs/gf863/cegar/cegar_model.pt` (`551 KB`, SHA `0a509c32…`) + `cegar_model.sha256`
- `outputs/gf863/cegar/train_manifest.json` (`225 KB`, SHA `bf6dd931…`) + `train_manifest.sha256`
- `outputs/gf863/cegar/raw.json` (`6.5 MB`, все `48` домов, `219` попыток × `4` ветви, полные стены/окна/метрики/маски/векторы контрпримера/тайминги; независимый пересчёт всех счётчиков совпал с `summary.json`)
- `outputs/gf863/cegar/summary.json` (`60 KB`)
- `outputs/gf863/cegar/initial/` (`exam_4attempts_eval.log`, `code_and_inputs_pre_run_fix.sha256`, `initial.sha256`)
- `outputs/gf863/cegar/artifacts.sha256` (итоговый манифест всех артефактов и кода)
