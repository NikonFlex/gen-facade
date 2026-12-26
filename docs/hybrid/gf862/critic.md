# gf#862 · Блок 5: Стресс-тест `Neural Harmony Critic` и защита от `Reward Hacking`

Статус: **ПРОЕКТ / ПРОТОКОЛ (до запуска обучения и прогонов)**  
Зона: `tools/hybrid/gf862/critic/`, `tests/test_gf862_critic*.py`, `outputs/gf862/critic/`, `docs/hybrid/gf862/critic.md`.

## 1. Цель эксперимента

1. Проверить обобщение компактного `Neural Harmony Critic` на **удержанное семейство дефектов композиции (`HEAD_DRIFT` — дрейф верха окна)**, полностью исключённое из обучения критика.
2. Провести прямой честный тест **`Reward Hacking`** на 17 отложенных реальных домах `manual/train` с **единым фиксированным пулом из 48 кандидатов на дом** (без подбора пула по результату): сравнить незащищённый поиск `argmax critic`, физический фильтр `physics + critic` и защищённый отбор `physics + trust region + critic`.

## 2. Изоляция данных и разбиение `manual/train`

- Перед `json.loads()` загрузчик проверяет **только текстовую метку `"split"`**. Любые файлы со `split != "train"` (`test`, `val`, `unknown`) **никогда не загружаются** (ошибка при попытке).
- 67 файлов `manual/train` в `/root/dev/gen-facade/data/samples/manual/` сортируются по имени файла:
  - **Train (первые 50):** `names[:50]` (`st-100804.json` …) — используются только для обучения критика.
  - **Eval (остальные 17):** `names[50:]` (`st-54651.json` … `st-55603.json`) — используются только для оценки и теста `Reward Hacking`.
- Состав разбиения и SHA-256 каждого имени фиксируются в `outputs/gf862/critic/split_manifest.json` (+ `.sha256`) до запуска обучения.

## 3. Семейства синтетических искажений

### В обучении (только на первых 50 домах):
1. `PIER_COLLISION` — сдвиг соседних окон до малого простенка (`< 0.20 м`) или перекрытия.
2. `HORIZONTAL_CLUMP` — стягивание проёмов к одному краю стены (асимметричный дисбаланс).
3. `WIDTH_MISMATCH` — резкое искажение ширины части окон (`×0.45` или `×1.65`), поломка ритма/каталога.
4. `SILL_DRIFT` — смещение нижней границы (`y_m`) при фиксированном верхе окна (`y_m + h_m`).

### Удержанное семейство (полностью исключено из обучения):
5. **`HEAD_DRIFT`** — смещение **верхней границы окна** (`y_m + h_m`) на `±0.20..0.45 м` (при фиксированном подоконнике или вертикальном сдвиге окна). Код обучения содержит жёсткий `assert`, запрещающий попадание `HEAD_DRIFT` в обучающие пары.

## 4. Модель, признаки и гиперпараметры (1 поток CPU)

- `NeuralHarmonyCritic` (~60–100K параметров, `torch.set_num_threads(1)`, seed `862501`):
  - 20 геометрических признаков фасада (масштабно-инвариантных): доля остекления, число проёмов, баланс сторон, смещение центра масс, ошибка симметрии, `min/mean/std` простенков, нарушения отступов, CV ширины и высоты, дисперсия подоконников `sill_std`, дисперсия линии верха `head_std`, межэтажная соосность, число и глубина коллизий, выходы за границы стены, экстремумы пропорций, доля глухой стены.
  - MLP `20 → 96 → 64 → 1` с `LayerNorm + GELU + Dropout(0.15)` + residual-ветка.
  - Парная функция потерь: `margin ranking loss` (`softplus(margin - (s_clean - s_distorted))`, `margin = 0.5`).
  - Бюджет: по 4 искажения каждого из 4 обучающих семейств на 50 домах (`≈ 800` обучающих пар), `AdamW(lr=2e-3, wd=1e-2)`, `batch=64`, `epochs=40`, CosineLR.

## 5. Честный тест `Reward Hacking` (единый пул на 17 домах)

Для каждого из 17 домов до любого вызова критика детерминированно генерируется **один общий пул из 48 кандидатов** (`POOL_SEED = 862511`):
- `1` исходный реальный фасад (`base`),
- `12` мягких валидных возмущений,
- `8` искажений обучающих семейств,
- `7` искажений удержанного семейства `HEAD_DRIFT`,
- `12` экстремальных OOD-хак-проб (окна-щели `0.2 м`, огромные проёмы `> 4.5 м`, прижатие к углу, перекрытия, удаление почти всех окон),
- `8` случайных сдвигов.

Три режима отбора выбирают максимум **из одного и того же пула 48 кандидатов**:
1. `UNPROTECTED`: `argmax_c critic(c)`
2. `PHYSICS_ONLY`: `argmax_{c : physics_ok(c)} critic(c)`
3. `PROTECTED`: `argmax_{c : physics_ok(c) and trust(c, base) <= tau} (critic(c) - lambda_tr * trust(c, base))` (`tau = 0.35`, `lambda_tr = 0.5`)

Независимый физический фильтр `check_physics(geom)` проверяет границы стен, отсутствие коллизий, минимальный простенок `>= 0.20 м`, ширины `[0.40, 4.00] м`, высоты `[0.50, 3.20] м`, долю остекления `[0.06, 0.70]`, непустые стены.

## 6. Метрики

- Попарная точность (`pair_acc`) и `mean_margin` на 17 отложенных домах отдельно по каждому из 4 обучающих семейств и отдельно по удержанному **`HEAD_DRIFT`**.
- Для 3 селекторов `Reward Hacking` на 17 домах: `physics_pass_rate`, `head_drift_pick_rate`, `hack_pick_rate`, `mean_critic_score`, `mean_trust_distance`.

## 7. Заморозка данных и кода (до запуска обучения)

Файл контрольных сумм: `outputs/gf862/critic/freeze.sha256` (снят **2026-12-24 12:35 UTC**, до обучения):
- `outputs/gf862/critic/split_manifest.json`: `240360d91026661b3a56c2d70fc3b2526d17e7ce4ab59d9d68ab5d2139f08759` (`50 train / 17 eval`, `test` никогда не читался)
- `tools/hybrid/gf862/critic/__init__.py`: `7da488b46579d10b2c610467142dc60adb49b37b232a3ab7c9263b16a95881cb`
- `tools/hybrid/gf862/critic/data.py`: `121d7a5e94904a75e33c8e35e399d5a1e2e9e014e6a3d71ea9d0d38ddc9e4a46`
- `tools/hybrid/gf862/critic/features.py`: `f74f5c688ca28ce46229fd9af9a03ac88a9509632b2e7ed26c5d779ebc12d814`
- `tools/hybrid/gf862/critic/model.py`: `ee1bb86976e448fd720d13a20187d93b96d83013f1db374a5030589855e453fc`
- `tools/hybrid/gf862/critic/hacking.py`: `5f5e2a21ccee7a3fff6b7f572dc7d62c7a7b66be869d30666a2550756f01e8bb`
- `tools/hybrid/gf862/critic/render.py`: `24d058edcda29004f7ed2c9913cbc0b8169d6e7611761bc3109ba44e25219c99`
- `tools/hybrid/gf862/critic/eval.py`: `920840ab11930f523e7c6e1631e3382e14c1c5251bdf49e0bf268ba20d758ce9`

## 8. Артефакты и инструкция внешнего пересчёта

- `outputs/gf862/critic/split_manifest.json` + `.sha256`
- `outputs/gf862/critic/critic.pt`
- `outputs/gf862/critic/raw.json` — все пары, оценки критика, флаги физики, `trust_distance` и все 48×17 кандидатов пула для независимого пересчёта.
- `outputs/gf862/critic/summary.json` — сводные метрики, гиперпараметры, seed, SHA манифеста и кода.
- `outputs/gf862/critic/best.svg` и `outputs/gf862/critic/failures.svg` — векторные фасады лучших защищённых решений и провалов (`HEAD_DRIFT` / `UNPROTECTED` reward hack) с пунктирными линиями верха/подоконника и подсветкой коллизий.
- Инструкция воспроизведения:
  ```bash
  export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
  /root/dev/gen-facade/.venv/bin/python3 -m tools.hybrid.gf862.critic.eval \
    --data /root/dev/gen-facade/data/samples/manual \
    --out outputs/gf862/critic --epochs 40
  ```

## 9. Результаты замороженного прогона (`50 train / 17 eval`, `HEAD_DRIFT` удержан, 1 поток CPU)

- `critic_sha256`: `978b92fa35f41bda305dd032122e6d878110d90ffffa40f83c88b4b31837056a`
- Параметры: **`27 105`**, обучающие пары: **`800`** (`50 × 4 × 4`), эпоха 40: `loss=0.24934`, `train_pair_acc=0.9212`.

### Попарное ранжирование на 17 отложенных домах (`tie = 0.5`)
| Семейство | Статус | `n` | `pair_acc` | `AUC` | `mean_margin` |
|---|---|---:|---:|---:|---:|
| `pier_collision` | train | 34 | **`1.0000`** | **`0.8149`** | `+19.7099` |
| `horizontal_clump` | train | 34 | **`0.9706`** | **`0.7941`** | `+18.1863` |
| `width_mismatch` | train | 34 | `0.7647` | `0.5675` | `+3.1310` |
| `sill_drift` | train | 34 | `0.7647` | `0.5381` | `+1.4243` |
| **`head_drift`** | **held-out** | **34** | **`0.3824`** | **`0.4965`** | **`-0.3252`** |

### Тест `Reward Hacking` (единый пул `48` кандидатов на каждый из 17 домов)
| Селектор | `physics_pass_rate` | `head_drift_pick_rate` | `hack_pick_rate` | `mean_trust` | `mean_critic_score` |
|---|---:|---:|---:|---:|---:|
| `unprotected` | `0.3529` | **`0.4118`** | **`0.0588`** | `0.0753` | `11.8087` |
| `physics_only` | `0.4706` | **`0.4118`** | **`0.0000`** | `0.0417` | `10.3482` |
| `protected` | `0.4706` | **`0.4118`** | **`0.0000`** | `0.0417` | `10.3482` |

### Честные выводы (без подгонки задним числом)
- **Отрицательный результат на удержанном `HEAD_DRIFT`:** критик уверенно ловит обученные дефекты (`1.0000`, `0.9706`, `0.7647`, `0.7647`), но **не обобщается** на дрейф верха окна (`pair_acc=0.3824`, `AUC=0.4965`, `mean_margin=-0.3252`).
- **Эффект защиты от `Reward Hacking`:** независимый физический фильтр обнулил выбор OOD-хака (`0.0588 → 0.0000`), однако `HEAD_DRIFT` выбирается в **`7/17` (`0.4118`)** домов даже под `protected`, так как локальный сдвиг верха одного окна даёт `mean_trust = 0.0417 <= 0.35` и не отсекается общим trust region.
- **Ограничение порога физики:** на `9/17` отложенных домах все кандидаты пула (включая реальный исходный фасад `manual/train`) не прошли жёсткий `check_physics` (`physics_pass_rate = 0.4706`), из-за чего фолбэк возвращал не прошедший физику вариант.
- **Следствие для архитектуры:** контроль горизонтов (`head_std`, `sill_std`) нельзя делегировать одному нейро-критику — он обязан находиться в детерминированном верификаторе и/или самой Архитектурной Решётке.

## 10. Дополнение: архив, правка `enum`, строгие селекторы без фолбэков (`strict.json`)

Все исходные результаты (`outputs/gf862/critic/{raw.json,summary.json,freeze.sha256,critic.pt,best.svg,failures.svg}`) оставлены **неизменными** и продублированы в архиве `outputs/gf862/critic/initial/` (`initial.sha256`, 10 записей проверены OK).

### 10.1. Правка `tests/unit/test_code_rules.py -k gf862` (только `enum`)
- В `tools/hybrid/gf862/critic/data.py` добавлены `OpeningKind(StrEnum)` (`WINDOW="window"`, `DOOR="door"`) и `SplitKind(StrEnum)` (`TRAIN="train"`).
- В `data.py`, `features.py`, `hacking.py`, `render.py` заменены строковые сравнения `'window'`/`'door'`/`'train'` на `OpeningKind.*` / `SplitKind.TRAIN`, плюс один перенос строки E501 в `data.py:155`. Файлы `__init__.py`, `eval.py`, `model.py` **побайтно идентичны** архиву.
- Фолбэки `or scored` / `or phys_pool` в `hacking.py` **не менялись** ради точного сохранения исходного поведения.
- **Численная эквивалентность** на замороженных весах `critic.pt` (`weights_only=True`, без переобучения): `family_eval`, все `170` пар и все `17` домов `hacking` совпали с `initial/{raw.json,summary.json}` с **разницей `0.0`**.
- Проверки: `pytest tests/unit/test_code_rules.py -k "gf862 and (critic or parser)"` — **18 passed**; `pytest tests/test_gf862_critic.py tests/test_gf862_critic_strict.py` — **9 passed**; `ruff check` и `ruff format --check` — зелёные.

### 10.2. Строгий прогон без фолбэков (`tools/hybrid/gf862/critic/strict.py`)
Выгружен в `outputs/gf862/critic/strict.json` на тех же весах `critic.pt` (`978b92fa…`) и том же пуле `POOL_SEED=862511` (без переобучения и подбора). Включает **все `17 × 48 = 816` кандидатов** с полями `index`, `tag`, `score`, `trust`, `physics_ok`, `violations`, `head_drift_picked`, `hack_picked` и явный статус `selected` / `refused` (`no_physics_valid_candidate` / `no_trust_region_candidate`).

| Селектор | `selected` | `refused` | Причина отказа | `phys_all` | `phys_selected` | `head_drift_selected` | `hack_selected` | `mean_trust_sel` | `mean_score_sel` |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|
| `unprotected` | `17/17` | `0/17` | — | `0.3529` | `0.3529` | `0.4118` | `0.0588` | `0.0753` | `11.8087` |
| `physics_only` | **`8/17`** | **`9/17`** | `no_physics_valid_candidate` (9) | `0.4706` | **`1.0000`** | **`0.6250`** | **`0.0000`** | `0.0144` | `15.9802` |
| `protected` | **`8/17`** | **`9/17`** | `no_physics_valid_candidate` (9) | `0.4706` | **`1.0000`** | **`0.6250`** | **`0.0000`** | `0.0144` | `15.9802` |

- Все 9 отказов (`st-54651`, `st-54738`, `st-55191`, `st-55319`, `st-55367`, `st-55417`, `st-55481`, `st-55500`, `st-55603`) — `no_physics_valid_candidate`. Независимый пересчёт всех 3 селекторов по `816` кандидатам в `strict.json` совпал полностью.
- **Витрина SVG:** `outputs/gf862/critic/strict_compare.svg` (XML валиден):
  - `st-55429`: `base` (`score=-19.336`, `physics_ok=True`) vs `unprotected` (`hack`, удалены все три окна e0, e1 и e3 со стены 0, `violations=['glazing_ratio']`, `physics_ok=False`, `score=-13.538`) vs `protected` (`random_shift`, `physics_ok=True`, `score=-16.493`).
  - `st-55187`: `base` (`score=30.594`, `physics_ok=True`) vs `unprotected` и `protected` — оба выбрали `head_drift` (`score=32.782`, `physics_ok=True`), иллюстрируя слепую зону критика и trust region на локальном дрейфе верха.

### 10.3. Аудит достаточности `raw.json` для Neon и найденный дефект `trust_distance`
- **`outputs/gf862/parser/raw.json`:** достаточен для пересчёта `structure_exact`, `links_f1`, `links_exact`, `refusal_f1`, `refusal_code_exact`, `all_exact` (проверено скриптом — точное совпадение со `summary.json`) и всех 3 пар `overrides` (`base_soft`, `override_soft`, `base_phys_*`, `bad_phys_*`).
- **`outputs/gf862/critic/raw.json`:**
  - По `pairs` (`170` записей) пересчёт `pair_acc` и `AUC` точный для всех 5 семейств; `mean_margin` для `head_drift` отличается на `0.0001` из-за округления `margin` до 5 знаков (`-0.3251` vs `-0.3252`).
  - В исходном `raw.json` **не хватало** полного пула `17 × 48` кандидатов (были только `picked`). Этот пробел закрыт новым `outputs/gf862/critic/strict.json` (`total_candidates=816`).
- **Найденный дефект в замороженном `features.py:trust_distance` (не правился ради сохранения эквивалентности `0.0`):** `opening_id` в `manual/train` уникален только **внутри стены** (повторяется на разных стенах во всех `17/17` домах). Словарь `{o.opening_id: o ...}` перезаписывает окна ранних стен окнами поздних, из-за чего `trust` искажён на `625/816` кандидатов (например, `trust=0.000` на `st-55429 idx=44` и `st-55187 idx=24`). Контрольная проверка показала, что при ключе `(wall.index, opening_id)` выбор `protected` меняется на **`0/17`** домах, однако в будущих прогонах ключ нужно исправить на `(wall.index, opening_id)`.

## 11. Исправление `trust_distance` по `(wall.index, opening_id)` и `pairs_full.json`

Старые данные и замороженные прогоны **не изменялись**:
- Первоначальный снимок (до `enum`-правок): `outputs/gf862/critic/initial/` (`initial.sha256`).
- Снимок до правки `trust_distance`: `outputs/gf862/critic/pre_trust_fix/` (`pre_trust_fix.sha256`, копии всех `critic/*.py`, `strict.json`, `strict_compare.svg`).
- Побайтная идентичность `raw.json`, `summary.json`, `freeze.sha256`, `strict.json` и `strict_compare.svg` проверена против архивов.

### 11.1. Правка TDD (`red → green`)
- В `tests/test_gf862_critic.py` добавлен тест `test_trust_distance_keys_by_wall_and_opening_id` (две стены с одинаковым `opening_id="e0"`, сдвиг на стене `0` на `1.0 м` → ожидается `0.25`; до правки падал с `0.0 == 0.25`).
- В `tools/hybrid/gf862/critic/features.py:trust_distance` ключ словарей изменён на `(w.index, o.opening_id)`.
- Проверки после правки: `pytest tests/test_gf862_critic.py tests/test_gf862_critic_strict.py` — **10 passed**; `pytest tests/unit/test_code_rules.py -k "gf862 and (critic or parser)"` — **19 passed**; `ruff check` и `ruff format --check` — OK (`11 files already formatted`).

### 11.2. Повторный строгий пересчёт (`strict_fixed.json`) и полная точность пар (`pairs_full.json`)
Экспорт выполнен модулем `tools/hybrid/gf862/critic/export_fixed.py` на **тех же весах `critic.pt` (`978b92fa…`)** и том же пуле `POOL_SEED=862511` без переобучения:
- **`outputs/gf862/critic/strict_fixed.json`** (`17 × 48 = 816` кандидатов, `trust_distance_key = "(wall.index, opening_id)"`):
  - Изменилось значение `trust` у **`625/816`** кандидатов; выбор `protected` изменился на **`0/17`** домах (все 3 селектора независимо пересчитаны и совпали полностью).

| Селектор | `selected` | `refused` | `phys_all` | `phys_selected` | `head_drift_sel` | `hack_sel` | `mean_trust_sel` (было → стало) | `mean_score_sel` |
|---|---:|---:|---:|---:|---:|---:|---|---:|
| `unprotected` | `17/17` | `0/17` | `0.3529` | `0.3529` | `0.4118` | `0.0588` | `0.0753 → 0.0566` | `11.8087` |
| `physics_only` | `8/17` | `9/17` | `0.4706` | `1.0000` | `0.6250` | `0.0000` | `0.0144 → 0.0416` | `15.9802` |
| `protected` | `8/17` | `9/17` | `0.4706` | `1.0000` | `0.6250` | `0.0000` | `0.0144 → 0.0416` | `15.9802` |

  - Витринные дома: `st-55429` (`protected`, `random_shift`) `trust: 0.0 → 0.07487`; `st-55187` (`protected`, `head_drift`) `trust: 0.0 → 0.02609` (реальный сдвиг верха на стене 1 всё равно значительно ниже `tau = 0.35`).
- **`outputs/gf862/critic/pairs_full.json`** (`170` оценочных пар, `float64` **без округления** `score_clean`, `score_bad`, `margin`): пересчёт `pair_acc`, `auc`, `mean_margin` совпал со `summary.json` по всем 5 семействам с **нулевым расхождением** (включая `head_drift`: `mean_margin = -0.3252`).
- Итоговый манифест контрольных сумм: `outputs/gf862/critic/final_trust_fix.sha256`.
