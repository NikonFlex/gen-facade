### Вердикт по E3 (`synthetic`, `learn`, `transfer`, `glazing`) и плану E4

Код [synthetic.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/synthetic.py), [learn.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/learn.py), [transfer.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/transfer.py) и [glazing.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/glazing.py) воспроизводим и чист от утечки реальных меток. **Отрицательный результат E3 надёжно подтверждён всеми тремя проверками** (`val`, `shift`, `glazing`, `dev82`). Однако перед E4 есть **2 критических риска** (несоответствие синтетики реальному входу и запуск E4 поверх вырожденного ранжировщика).

---

### Critical

1. **Системное несоответствие синтетического задания реальному `dev82`**
   - **Смешение дверей и `forbidden` в признаках:** в [synthetic.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/synthetic.py#L40) `row.blocked` содержит только 0–1 дверь (без `forbidden`, `runs` и вырезов силуэта). В [transfer.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/transfer.py#L24) `rows(sheet, False)` кладёт в `row.blocked` **двери вместе с `side.forbidden`** ([data.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/data.py#L27)), поэтому `features()` на `dev82` считает запретные зоны «дверями» (`len(doors)`, шаг `length / (boxes + doors)`, `min(near)`).
   - **Сдвиг плотности окон:** на `val` в среднем **2,27 окна/ряд** (4546/2000), на `dev82` — **1,42 окна/ряд** (626/440) при гораздо большей доле пустых стен. Из-за этого ансамбль на `dev82` **схлопнулся в `grid` на 76 из 82 домов** (93%).
   - **Все 4 среза опровергли обученный ранжировщик:**
     - `val` ([learn.json](file:///root/dev/gen-facade-hybrid/tmp/hybrid/learn.json)): `linear`/`saturated` (**0,3296**) бьют `ensemble` (**0,3217**) и все 3 сида;
     - `shift`: `sparse` (**0,2215**) и `linear` (**0,1914**) выше, а `ensemble` (**0,1847**) **проиграл собственной перестановке `shuffle` (0,1865)**;
     - `glazing` ([glazing.json](file:///root/dev/gen-facade-hybrid/tmp/hybrid/glazing.json)): простой `grid` (**0,3514**) бьёт `ensemble` (**0,3390**) и все сиды;
     - `dev82` ([transfer.json](file:///root/dev/gen-facade-hybrid/tmp/hybrid/transfer.json)): `ensemble` (**0,1327**) на уровне `shuffle` (**0,1316**) и ниже `saturated` (**0,1384**) и `sparse` (**0,1493**).

2. **Риск пустого E4 поверх вырожденного ранжировщика**
   - Если в E4 комбинировать стены только по прогнозу ансамбля E3 (который на `dev82` почти всегда выбирает `grid`), то независимый выбор, максимизация отношения и мягкое согласование сольются в один и тот же `grid` и не проверят сам механизм совместного выбора.
   - **Для E4 обязательно:** прогонять сравнение механизмов согласования (а) на **невырожденном скорере** (например, `saturated`, который в `transfer.json` реально распределяет выбор между `grid`/`pairs`/`sparse`/`compact`/`left`), (б) на ансамбле E3 (как диагностику), и (в) на **стенном оракуле (`wall-oracle`)**, чтобы отделить потолок пересборки стен от качества ранжировщика и измерить цену согласования `λ`.

---

### Major

1. **Точность оптимизатора отношения сумм в E4**
   - В [README.md](file:///root/dev/gen-facade-hybrid/docs/hybrid/README.md#L49) указана «максимизация отношения сумм по дому» (`2·ΣTP_i / (Σtotal_i + Σn_i)`). Эта дробная цель **не сепарабельна по стенам**: независимый `argmax` по каждой стене её не максимизирует. Нужен точный решатель (перебор/ДП/Динкельбах по стенам дома), и заявленная сверка с полным перебором на игрушечном доме при `λ=0` обязательна.
2. **Обновить сводку E3 в [README.md](file:///root/dev/gen-facade-hybrid/docs/hybrid/README.md#L48) результатами `glazing.json`**
   - [glazing.json](file:///root/dev/gen-facade-hybrid/tmp/hybrid/glazing.json) уже посчитан (`grid` 0,3514 > `ensemble` 0,3390 > `linear` 0,3215 > `shuffle` 0,3148), но в сводке [README.md](file:///root/dev/gen-facade-hybrid/docs/hybrid/README.md#L48) ещё не отражён (строка 45 помечена `[не проверено]`).
3. **Влияние оформления из [gf-0783.md](file:///root/dev/gen-facade-hybrid/docs/tasks/gf-0783.md#L22)**
   - E4 согласует только схемы осей между сторонами при фиксированном оформлении; чтобы закрыть требование «отделить влияние оформления» (проба обрамления `t` и потери деталей из `experiments.md` §2), нужно явно запланировать отдельную серию/пробу с оформлением после E4.

---

### Minor

1. **Проверка `wall_f1` в [transfer.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/transfer.py#L42):** формула `fn - sum(missing)` математически точна для текущего пула E2 (поскольку ни один из 8 генераторов не ставит окна выше `spec.floors`), но при появлении генераторов с фронтонными окнами её придётся считать поэтажно.
2. **Почему `linear == saturated` на `val` и `glazing`, но различаются на `dev82`:** на одном ряду монотонное насыщение `-min(delta, 1.2)` не меняет `argmax` (если не все 8 кандидатов упёрлись в порог), а при суммировании по рядам дома в [transfer.py](file:///root/dev/gen-facade-hybrid/tools/hybrid/transfer.py#L31) насыщение ограничивает влияние одного выбросного ряда — отсюда `+0,0079` F1 (`0,1384` vs `0,1305`) на `dev82`. Стоит упомянуть это в разборе.
