# gf#861 — Навигация для агента-ревьюера (Studio 3.7 · Neuro-Symbolic Agentic Architecture)

Эта ветка (`research/gf861-agentic-studio37`) содержит полный код, тесты, протоколы, замороженные входы/ответы моделей и независимые сводки по задаче **[gf#861](../../tasks/gf-0861.md)** (переход от микрогеометрии и выбора по цифрам к открытому синтезу программ в полном JSON-DSL Студии 3.7 с графом комнат и точечным `Patch` по физическим датчикам).

## 1. С чего начинать чтение (главные документы)

00. **Целевая архитектура диплома после ревью с научруком (`Grid-MaskGIT` над Архитектурной Решёткой + Гибридный Верификатор + `Diversity-GRPO`):**
   - Полное текстовое описание: [grid-maskgit-proposal.md](grid-maskgit-proposal.md)
   - Интерактивная карта всего диплома (4 зоны): [diploma-map.html](diploma-map.html) (`https://nikusya-vps--8861.getbb.app/diploma-map/`)
   - Граф агентского рантайма крупным планом: [method-graph.html](method-graph.html) (`https://nikusya-vps--8861.getbb.app/method-graph/`)
0. **Сводка трёх экспериментальных серий (`v0.1 → v0.2 → v0.3`):**
   - Мастер-сводка пилотов: [iteration2-plan.md](iteration2-plan.md)
   - Интерактивная граф-карта пилота микро-бюро: [pitch-map.html](pitch-map.html) (`https://nikusya-vps--8861.getbb.app/pitch/`)
1. **Постановка и полный журнал всех трёх этапов:** [docs/tasks/gf-0861.md](../../tasks/gf-0861.md)
1а. **Этап 3 (`v0.3` — «Микро-бюро на CPU»: 4 обученные PyTorch-сети `2,02M` параметров / `8,14 МБ` + Ablation):**
   - **Главный отчёт и таблица Ablation (`B = 6/12` домов и `20/48` брифов при `97,7%` сборок на CPU; эффект сужения портфеля в `Full` при `99,8%` сборок):** [v3/results.md](v3/results.md)
   - **Архитектура 4 сетей, протокол, поправка бюджета, интервалы и 40 новых RU-запросов (`36/40`):** [v3/architecture.md](v3/architecture.md) · [v3/protocol.md](v3/protocol.md) · [v3/compute.md](v3/compute.md) · [v3/intervals.md](v3/intervals.md) · [v3/ru40.txt](v3/ru40.txt) · [v3/README.md](v3/README.md)
   - **Замороженные сводки и аудит `v0.3`:** [v3/frozen/summary.json](v3/frozen/summary.json) · [v3/frozen/audit.json](v3/frozen/audit.json) · [v3/frozen/effects.json](v3/frozen/effects.json) · [v3/frozen/gap.json](v3/frozen/gap.json) · [v3/frozen/intent-final.json](v3/frozen/intent-final.json)
2. **Этап 2 (`v0.2` — прорыв: Открытый JSON-DSL + Граф комнат + Точечный Patch в рефлексии):**
   - **Главный отчёт и таблицы результатов (`9/12` vs `4/12` у `B_rand`, `+41.7 п.п. [+16.7 … +66.7]`):** [v2/results.md](v2/results.md)
   - **Все 14 метрик и парные 95% ДИ (bootstrap `10 000`, `seed=861`):** [v2/intervals.md](v2/intervals.md) и [v2/summary.json](v2/summary.json)
   - **Диагностика исходов всех 288 патчей и отказов:** [v2/diagnostic.json](v2/diagnostic.json)
   - **Замороженный до прогона протокол:** [v2/protocol.md](v2/protocol.md)
   - **Инструкция по воспроизведению без вызова LLM (replay по записанным ответам):** [v2/README.md](v2/README.md)
   - **Замороженные входы, графы, 144 сырых ответа Teacher-модели и пилот SFT-корпуса (73 диалога):**
     - [v2/frozen/panel.json](v2/frozen/panel.json) · [v2/frozen/graphs.json](v2/frozen/graphs.json) · [v2/frozen/contours.json](v2/frozen/contours.json) · [v2/frozen/freeze.json](v2/frozen/freeze.json)
     - [v2/frozen/predictions.json](v2/frozen/predictions.json) (все 144 ответа `q01..q12 × 4 брифа × 3 шага`)
     - [v2/frozen/distill-sft.jsonl](v2/frozen/distill-sft.jsonl) (73 чистых обучающих диалога: 25 программ + 48 патчей на независимых домах `u01..u04`)
3. **Этап 1 (`v0.1` — контрольный отрицательный результат с выбором из 9 направлений меню и позиционным bias `93/96` у zero-shot Qwen3-4B):**
   - Отчёт: [results.md](results.md) · Протокол: [protocol.md](protocol.md) · Контракт базового DSL: [contract.md](contract.md) · Сводка: [summary.json](summary.json) · Замороженные 192 ответа: [frozen/predictions.json](frozen/predictions.json)

## 2. Где лежит код (3 слоя архитектуры)

- **Параметрический движок и физический симулятор Студии 3.7 (база):**
  - `tools/hybrid/fresh/synth/core.mjs` — ядро генерации геометрии, крыш, развёрток SVG и 3D;
  - `tools/hybrid/fresh/synth/styles21.mjs`, `decor21.mjs`, `registry21.mjs` — 24 стилевых профиля и реестр архитектурных деталей (93 применённых кода в корпусе GF37);
  - `tools/hybrid/fresh/arch37/catalogue.mjs` — 5-см сетка и приведение к каталогу ≤3 типоразмеров окон;
  - `tools/hybrid/gf11/{level.mjs,measure.mjs,visibility.mjs}` — выравнивание единого верха окон (`levelled`), расчёт освещённости комнат (лк) и видимости спален из 201 точки улицы.
- **Компилятор DSL и паспорт Инженерного Критика (`gf#861`):**
  - `tools/hybrid/gf861/engine/{program.mjs,ops.mjs,codes.mjs,passport.mjs,index.mjs}` — компиляция программы DSL → `catalogue → ops (split/shift/remove) → levelled → checkGrid → generate → 201-point visibility & lux passport`;
  - `tools/hybrid/gf861/judge.mjs` — проверка жёстких допусков (`gates`), условий 4 контрастных брифов (`light`, `private`, `modern`, `classic`), Парето-фронта и двойного критерия разнообразия портфеля (`windowChange && plasticChange`).
- **Агентский цикл `v0.2` (Открытый синтез JSON-DSL + Граф комнат + Точечный Patch):**
  - `tools/hybrid/gf861/v2/graph.mjs` — извлечение полного графа комнат, наружных стен, ориентаций (`street/garden/side`), проекций соседей и базовых окон + покомнатный диагноз критика;
  - `tools/hybrid/gf861/v2/dsl.mjs` — схема открытого 12-полевого JSON-DSL, честный генератор открытого случайного поиска `B_rand` и применение инкрементального `Patch` (1–4 поля к выбранному родителю с побайтовым сохранением остальных полей);
  - `tools/hybrid/gf861/v2/{prompt.mjs,search.mjs,teacher.py,run.mjs}` — промпты стартовой тройки и двух раундов `Patch`, строгий бюджет `K = 9` слотов, изолированный вызов модели без доступа к репо и детерминированный `replay`;
  - `tools/hybrid/gf861/v2/training/{propose.mjs,select.py}` и `v2/analysis/{changes.mjs,results.py,corpus.py}` — фильтрация контуров (`near > 0.05` к тесту), расчёт bootstrap ДИ и сборка SFT-корпуса для дистилляции в `QLoRA Qwen3-4B`.

## 3. Быстрый запуск автотестов и пересчёта из клона ветки

```bash
# 1. Быстрые модульные тесты компилятора DSL, графа комнат, патчей, бюджета и статистики (Node 22 + Python 3.12):
GF37_FINAL=1 node --test tests/gf861-*.test.mjs
GF37_FINAL=1 python3 -m pytest -q tests/test_gf861*.py

# 2. Полный детерминированный пересчёт всех 12 домов v0.2 из закоммиченных ответов (без запуска LLM!):
mkdir -p outputs/gf861-v2/predictions
cp docs/hybrid/gf861/v2/frozen/{contours.json,freeze.json,graphs.json,panel.json} outputs/gf861-v2/
python3 -c 'import json, pathlib; d=json.loads(pathlib.Path("docs/hybrid/gf861/v2/frozen/predictions.json").read_text()); [pathlib.Path(f"outputs/gf861-v2/predictions/{k}.json").write_text(json.dumps(v, ensure_ascii=False, indent=2)+"\n") for k,v in d.items()]'
GF37_FINAL=1 node tools/hybrid/gf861/v2/run.mjs replay
GF37_FINAL=1 node tools/hybrid/gf861/v2/analysis/changes.mjs > outputs/gf861-v2/changes.json
GF37_FINAL=1 python3 -m tools.hybrid.gf861.v2.analysis.results
```
