# gf#960 · Контекст и матрица смежных работ: LayoutDM, GEPMA, ARCH-Elites, свет, приватность, соседи, разнообразие

Дата: 2026-12-30
Задача: [gf-0960.md](../tasks/gf-0960.md) (часть gf#938).
Предварительные выгрузки: `tmp/selection/960` (resume), `tmp/selection/p960` (precheck `chk-246214e34c`), `tmp/selection/938`.
Ограничение этого файла: обзор, проверка доступности кода/ресурсов и условия сравнения. **Модели не запускались, `TEST` не открывался, платные API и внешняя запись не выполнялись.**

---

## 1. Вывод и роль этой части в #960

В круге `LayoutDM`, `GEPMA`, `ARCH-Elites` и работ по свету, приватности, соседней застройке и разнообразию **прямой конкурент по всему контракту** (принять план и описание и вернуть все стороны с измеримыми векторными элементами) **не подтверждён**. Это ограничение обзора; заявлять первенство по его результатам нельзя.

В полном объёме #960 ближайшим по входу является **ArchAI 2.0** (план → растровый фасад; см. [960.md](960.md)), а **Pro-DG** решает смежную задачу редактирования существующего фото фасада по процедурному дереву с растровым выходом (сверены в разделе 4). Работы настоящего файла — **смежные ориентиры и компоненты сравнения**:
- **LayoutDM** — воспроизводимый дискретный диффузионный генератор 2D-раскладок (архивированный код `Apache-2.0`, веса доступны по прямой ссылке `HTTP 200`, ~383 MiB) и канонический источник layout-метрик (`alignment`, `overlap`, `max IoU`, `violation`).
- **GEPMA** — оптимизация параметров фасада по свету (`sDA`) и энергии (`EUI`) через `HAG + NSGA-II` (публичного кода нет; полный текст Elsevier закрыт).
- **ARCH-Elites** — `MAP-Elites` с суррогатом `InFraRed` для городского дизайна; образец Quality-Diversity, но на уровне кварталов, а не окон фасада.
- **Свет / приватность / соседи** — работы 2021–2026 годов подтверждают, что `sDA`/облучение, визуальная экспозиция (приватность) и затенение соседями уже формализуются, но преимущественно в связке с параметрической оптимизацией (Rhino/Grasshopper) или растровыми GAN-суррогатами, без векторного синтеза фасада по плану.
- **Разнообразие** — `BC-Diffusion` (ESANN 2026), `DiversiTree` (2022), `GDPP` (2019), `MO-PaDGAN` (2021) дают измерители и механизмы борьбы с коллапсом разнообразия.

---

## 2. Полная матрица по критериям #960

Обозначения типа: **Смежная (генератор)**, **Смежная (оптимизация/QD)**, **Смежная (физика/приватность)**, **Смежная (разнообразие)**.
Отсутствующие в проверенных метаданных/абстрактах сведения явно помечены `[нет в проверенном источнике]`.

| Работа | Тип | Первичный URL и локатор | Задача | Вход → Выход | Архитектура / метод | Данные | Метрики | Опубликованные результаты | Вычислительный бюджет | Статус проверки |
|---|---|---|---|---|---|---|---|---|---|---|
| **LayoutDM** (Inoue et al., CVPR 2023) | Смежная (генератор и метрики) | [arXiv:2303.08137v1](https://arxiv.org/abs/2303.08137v1) (DOI `10.48550/arXiv.2303.08137`); код: [CyberAgentAILab/layout-dm](https://github.com/CyberAgentAILab/layout-dm) (`metric.py`, `eval.py`) | Управляемая генерация 2D-раскладок прямоугольников | Ограничения типов/позиций → квантованные bbox и классы | Дискретная диффузия (discrete state-space diffusion) на PyTorch + Hydra | Rico, PubLayNet (в UI/документах; конфиги `rico25.yaml`, `publaynet.yaml`, `max_seq_length: 25`) | FID (layout classifier), Max. IoU, Overlap, Alignment, mIoU, violation | Из PDF (табл. 1, `C→S+P`): Rico FID **3,55**, Max. IoU **0,277**; PubLayNet FID **7,95**; табл. 2 (uncond): Rico FID **6,65**, PubLayNet FID **13,9** (3 запуска) | ~**12M** параметров, `T=100`, AdamW; README требует 1 GPU (`CUDA_VISIBLE_DEVICES`); время обучения `[нет в извлечённом тексте]` | `[проверено: PDF arXiv:2303.08137v1, GitHub API, pyproject.toml, HEAD release zip, YAML датасетов]` |
| **GEPMA** (Wang, Lu, Zhang, *J. Building Engineering* Vol. 105, 112481, 2025) | Смежная (оптимизация) | [DOI:10.1016/j.jobe.2025.112481](https://doi.org/10.1016/j.jobe.2025.112481); [ScienceDirect](https://www.sciencedirect.com/science/article/pii/S2352710225007181) (из `cards.tsv` `A091.1`) | Генеративный дизайн раскладки фасада под свет и энергию | Заданный иерархический граф `HAG` → параметры фасада на фронте Парето | Декодирование `HAG` + инженерная симуляция + `NSGA-II` | Кейс-стади одного жилого здания в Китае | `sDA` (дневная освещённость), `EUI` (удельное энергопотребление) | По `docs/papers.md`: `sDA` +7,71 % в среднем (до 12,02 %), `EUI` −0,40 % в среднем (до 0,62 %) `[не проверено по первичному тексту]` | `[нет в проверенном источнике]` | `[проверено: OpenAlex API 2026-12-30: OA hybrid; полный текст закрыт, числа перенесены из docs/papers.md]` |
| **ARCH-Elites** (Galanos, Liapis, Yannakakis, Koenig, GECCO '21) | Смежная (QD / урбан) | [arXiv:2104.08774v1](https://arxiv.org/abs/2104.08774v1); DOI `10.1145/3449726.3459490` | Перекомпоновка городской застройки по плотности и ветру | Полигоны и высоты застройки → архив разнообразных мастерпланов | `MAP-Elites` + суррогатная модель ветра `InFraRed` | 2 реальных участка в Бостоне (США: Harvard, MIT) | Плотность (`FSI`) vs ветровой комфорт/опасность ($B_c, B_d$ при 17 м/с), Coverage, QD-score | Из PDF (табл. 1, 10 прогонов): Harvard Coverage **0,46**, Max FSI **1,01**, QD-score **175**; MIT Coverage **0,29**, Max FSI **1,63**, QD-score **175** | Карта 20×20, **2 000** выборов (**4 000** оценок)/прогон, «within a few hours» с `InFraRed` (вместо недели симуляции) | `[проверено: PDF arXiv:2104.08774v1 2026-12-30]` |
| **MAP-Elites under constraints** (Fioravanzo & Iacca, 2019) | Смежная (QD с ограничениями) | [arXiv:1902.00703v4](https://arxiv.org/abs/1902.00703v4) (из `cards.tsv` `G035.1`) | Поиск разнообразных решений при жёстких и мягких ограничениях | Задача оптимизации с ограничениями → архив ячеек поведения | Варианты `MAP-Elites` с обработкой нарушений ограничений | Тестовые задачи оптимизации (не архитектура) | Покрытие ячеек, QD-score, доля допустимых решений | `[не выписано из PDF]` | `[нет в проверенном источнике]` | `[проверено: arXiv API 2026-12-30]` |
| **Facade Unfolding and GANs for Rapid Visual Prediction of Indoor Daylight Autonomy** (An, Zhang, Si, Ma, *Buildings* 2026) | Смежная (физика / свет) | [DOI:10.3390/buildings16020351](https://doi.org/10.3390/buildings16020351); PDF: [https://www.mdpi.com/2075-5309/16/2/351/pdf](https://www.mdpi.com/2075-5309/16/2/351/pdf) | Быстрый прогноз `sDA` по развёртке 3D-фасада | 2D-развёртка фасада → карта `sDA` | Условный GAN (в поиске упомянут Pix2pixHD `[не проверено по полному тексту]`) | `[нет в проверенном источнике]` | `sDA`, точность визуального прогноза | `[не выписано из PDF]` | `[нет в проверенном источнике]` | `[проверено: OpenAlex API 2026-12-30: авторы, год, DOI, PDF URL]` |
| **SolarGAN** (*Energy and AI*, 2022) | Смежная (физика / солнечное облучение) | [DOI:10.1016/j.egyai.2022.100223](https://doi.org/10.1016/j.egyai.2022.100223) | Синтез годовых рядов солнечного облучения на городских фасадах | Контекст фасада → временной ряд облучения | Deep Generative Networks | `[нет в проверенном источнике]` | Точность распределения солнечной радиации | `[не выписано из PDF]` | `[нет в проверенном источнике]` | `[проверено: OpenAlex API 2026-12-30: название, DOI, год]` |
| **Validating Daylight, View, and Privacy Metrics through In-Situ Experiments in NYC Residential Units** (Kim, Kral, Dogan, SimBuild 2026) | Смежная (свет + вид + приватность + соседи) | [DOI:10.26868/30680611.2026.1363](https://doi.org/10.26868/30680611.2026.1363); PDF: [PDF](https://publications.ibpsa.org/proceedings/simbuild/2026/papers/simbuild2026_1363.pdf) | Валидация метрик дневного света, вида и приватности в плотной застройке | Жилые помещения и окружение → эмпирическая проверка метрик | Натурные измерения и опрос (in-situ experiments) | Жилые квартиры в Нью-Йорке | Свет, вид, визуальная приватность | `[не выписано из PDF]` | Не применимо (натурный эксперимент) | `[проверено: OpenAlex API 2026-12-30: авторы, конференция, OA PDF URL]` |
| **A Quantitative Method for Evaluation of Visual Privacy in Residential Environments** (Zheng, Wu, Wei, Yan, *Buildings* 2021) | Смежная (приватность) | [DOI:10.3390/buildings11070272](https://doi.org/10.3390/buildings11070272); PDF: [https://www.mdpi.com/2075-5309/11/7/272/pdf](https://www.mdpi.com/2075-5309/11/7/272/pdf) | Количественная оценка визуальной приватности жилых окон | Геометрия дома и соседней застройки → числовая оценка приватности | Геометрический метод оценки визуальной экспозиции | Жилая среда | Индекс визуальной приватности | `[не выписано из PDF]` | `[нет в проверенном источнике]` | `[проверено: OpenAlex API 2026-12-30: авторы, журнал, OA PDF URL]` |
| **Boundary-Constrained Diffusion Models for Floorplan Generation: Balancing Realism and Diversity** (Stoppani, Bacciu, Mokarizadeh, ESANN 2026) | Смежная (разнообразие планов) | [DOI:10.14428/esann/2026.es2026-75](https://doi.org/10.14428/esann/2026.es2026-75) | Баланс реализма и разнообразия векторных планов при фиксированном контуре | Граница здания → множество планов | Диффузия с ограничением по границе | Планировки (не фасады) | FID, Diversity Score (`DS`) | `[не выписано из PDF]` | `[нет в проверенном источнике]` | `[проверено: OpenAlex API 2026-12-30: авторы, ESANN 2026, DOI]` |
| **DiversiTree** (2022) | Смежная (разнообразие + дискретная оптимизация) | [arXiv:2204.03822v3](https://arxiv.org/abs/2204.03822v3) (из `cards.tsv` `D094.1`) | Поиск разнообразных почти оптимальных решений в MILP | Задача смешанного целочисленного программирования + порог потери от лучшего → набор решений | Поиск в дереве ветвлений с учётом разнообразия | Бенчмарки MILP | Целевое значение, попарное расстояние между решениями | `[не выписано из PDF]` | `[нет в проверенном источнике]` | `[проверено: arXiv API 2026-12-30]` |
| **GDPP** (Elfeki, Couprie, Riviere, Elhoseiny, ICML 2019, PMLR 97:1774–1783) | Смежная (разнообразие / DPP) | [PMLR v97](https://proceedings.mlr.press/v97/elfeki19a.html); [PDF](https://proceedings.mlr.press/v97/elfeki19a/elfeki19a.pdf) | Подавление коллапса мод через Determinantal Point Process | Данные → генератор с DPP-регуляризацией | Неуправляемый DPP loss для GAN/VAE | Изображения/генеративные задачи | Разнообразие по DPP-ядру, качество выборки | `[не выписано из PDF]` | `[нет в проверенном источнике]` | `[проверено: PMLR HTML + HEAD PDF HTTP 200 (1 167 726 байт) 2026-12-30]` |
| **MO-PaDGAN** (Chen & Ahmed, *Applied Soft Computing* 2021) | Смежная (разнообразие + качество) | [DOI:10.1016/j.asoc.2021.107909](https://doi.org/10.1016/j.asoc.2021.107909) | Многокритериальный синтез разнообразных инженерных дизайнов | Пространство параметров → множество разнообразных решений | GAN + DPP kernel в функции потерь | Инженерные дизайны (не фасады) | Качество по нескольким целям + DPP-разнообразие | `[не выписано из PDF]` | `[нет в проверенном источнике]` | `[проверено: OpenAlex API 2026-12-30: авторы, год, DOI]` |

> **Заметка о пойманной ошибке веб-поиска:** `https://doi.org/10.1016/j.enbuild.2020.109849` в выдаче поиска приписывался Pilechiha & Mahdavinejad (2020), но проверка через OpenAlex API показала, что это *Transaction costs as a barrier in the renovation decision-making process* (Ebrahimigharehbaghi et al., 2020). **В матрицу не включён.** Для Pilechiha & Mahdavinejad нужно отдельно уточнить DOI в день 2. Аналогично `arXiv:2602.02323` оказался статьёй по астрофизике (JWST), а работа по разнообразию планов нашлась по точному DOI `10.14428/esann/2026.es2026-75`.

---

## 3. Проверка доступности кода, лицензий, весов и зависимостей

| Кандидат / ресурс | Репозиторий | Статус | Лицензия | Веса / релиз | Зависимости / барьер | Запускалось? |
|---|---|---|---|---|---|---|
| **LayoutDM** | [CyberAgentAILab/layout-dm](https://github.com/CyberAgentAILab/layout-dm) | `archived: true`, `pushed_at: 2023-10-24`, `stars: 296` | `Apache-2.0` | `layoutdm_starter.zip` — `HTTP 200`, `401 583 484` байт (~383 MiB), включает `datasets/`, `pretrained_weights/`, `fid_weights/`, `clustering_weights/` (конфиги `rico25.yaml`, `publaynet.yaml`; фактическое содержимое архива не распаковывалось) | Python `3.7.x`, `torch 1.10.2+cu113`, `torch-scatter/sparse`, `tensorflow 2.8`, `hydra-core 1.1.2`, Poetry; README предупреждает о сбоях multi-GPU | **Нет** (по ограничению #960) |
| **pyribs** (библиотека QD / `MAP-Elites`, ориентир для ARCH-Elites) | [icaros-usc/pyribs](https://github.com/icaros-usc/pyribs) | `archived: false`, `pushed_at: 2026-11-23`, `stars: 277` | `MIT` | Не требуются (алгоритмическая библиотека) | Из `pyproject.toml`: `array_api_compat`, `numba>=0.51.0`, `numpy>=2.0.0`, `numpy_groupies>=0.9.16`, `pandas>=1.0.0`, `scikit-learn>=1.1.0`, `scipy>=1.7.0`, `sortedcontainers>=2.0.0`, `threadpoolctl>=3.0.0`, `typing-extensions>=4.12.0` (опц. `visualize`: `matplotlib`, `shapely>=2.0.0`, `seaborn`) | **Нет** |
| **GEPMA** | Публичный репозиторий не найден (поиск OpenAlex/веб) | — | Статья Open Access hybrid (Elsevier) | Нет | Требуется `HAG` + симулятор `sDA`/`EUI` (обычно Rhino/Grasshopper + Radiance) | **Нет** |
| **ARCH-Elites** | Отдельный официальный пакет `ARCH-Elites` не найден | — | — | Суррогат `InFraRed` отдельно не проверялся | Концепция воспроизводима на `pyribs` + локальном оценщике | **Нет** |
| **WroFacade / NeoFaçade** | [Tenements-facades-project/wrofacade](https://github.com/Tenements-facades-project/wrofacade) (снимок `c109fcb` в [960.md](960.md)) | `archived: false`, `pushed_at: 2026-12-03`, `stars: 1`; описание: *«Historic facades generation with AI, accepting user requirements»* | Нет распознанной лицензии (`license: null` в GitHub API); датасет `neofacade` на Kaggle: CC BY 4.0 `[не проверено по карточке Kaggle]` | **Весов нет** (по [960-generation.md](960-generation.md): в `checkpoints/stackGan/` только `facade_3stages_color.yml`, 534 байта; `releases` пуст, ссылок на загрузку в `README.md` нет) | Исторические городские таунхаусы Вроцлава, не ИЖС по плану; статья `10.37190/arc240408` (Diamond OA, 2024) | **Нет** |

---

## 4. Сверка с `docs/papers.md`, `gf#782` и `gf#947`

1. **`docs/papers.md`:**
   - **ArchAI 2.0** (`https://doi.org/10.3390/buildings16214279`, Gold OA, PDF `https://www.mdpi.com/2075-5309/16/21/4279/pdf`, подтверждено OpenAlex 2026-12-30) — в `docs/papers.md:634` зафиксировано, что его `micro F1 = 0,297` (87 случаев, допуск 0,08 ширины фасада) считается по колонкам проёмов, и его **нельзя** напрямую сравнивать с F1 прямоугольников по IoU в `FacadeBench` (`[не проверено по первичному PDF в этом заходе]`). В матрице: 657 пар план–фото с ArchDaily, выход растровый (ControlNet + SD 1.5), скрипты оценки по академическому запросу.
   - **Pro-DG** (`https://arxiv.org/abs/2504.01571v2`, *CGF* 2026) — в `docs/papers.md:429-468` зафиксировано: смежная задача редактирования существующего фото фасада по процедурному дереву, выход растровый, векторного выхода нет, публичного кода не найдено.
   - **GEPMA** — запись в `docs/papers.md:252-258` согласуется с OpenAlex API (`2025`, *J. Building Engineering* Vol. 105, 112481, `10.1016/j.jobe.2025.112481`); численные приросты `sDA`/`EUI` помечены как `[не проверено по первичному тексту]`.
   - **LayoutDM** — в `docs/papers.md:639,648` уже есть ссылка на `metric.py` и статус архивного репозитория (`Apache-2.0`); в настоящем файле дополнительно проверены зависимости `pyproject.toml` и живой `layoutdm_starter.zip` (`HTTP 200`, 401 583 484 B).
2. **`docs/tasks/gf-0782.md`:** задача открыта, низ пуст; прежний поиск сохранён в git (`01703520:docs/generation-study/cards.tsv`, **105 карточек** без строки заголовка; всего 106 строк). Оттуда в нашу матрицу подтянуты `F014.1` (ArchAI 2.0), `A091.1` (GEPMA), `A025.3` (Pro-DG), `G035.1` (`MAP-Elites under constraints`, `1902.00703`), `D094.1` (`DiversiTree`, `2204.03822`), `C004.1` (`LayoutDM`, `2303.08137`).
3. **`docs/tasks/gf-0947.md` (круг алгоритмов управляемого декодирования для LUME):** задача открыта, низ пуст. Перечисленные 6 работ существуют на arXiv (проверено веб-поиском 2026-12-30; **первоначальный статус — только существование и аннотация, без попытки сведения**):
   - `FactorDLM` (`arXiv:2609.32900`) — factor-graph + variable elimination для точного совместного декодирования DLM.
   - `TWISTER` (`arXiv:2609.35609`) — automaton-twisted SMC с Doob $h$-transform.
   - `COFFEE` (`arXiv:2609.35924`) — compiled state machines для глобальных целей в дискретной диффузии.
   - `Primal-Dual Guided Decoding` (`arXiv:2605.09749`) — онлайн-оптимизация при денойзинге.
   - `CDD` (`arXiv:2503.09790`) — training-free оптимизация/проекция ограничений.
   - `D-DOIT` (`arXiv:2610.04938`) — reward-guided дискретная диффузия через Doob $h$-transform.
   Эти работы относятся к **механизму вывода** (шаг 4 / #947), а не к предметным конкурентам по четырём фасадам ИЖС; их нельзя смешивать в одной рейтинговой таблице с `ArchAI 2.0` или `GEPMA`.

---

## 5. Короткий список методов для сравнения и запасной вариант

1. **Основной ориентир по геометрии 2D-раскладок:** **LayoutDM** (`Apache-2.0`, веса доступны) — использовать его метрики (`alignment`, `overlap`, `max IoU`, `violation`) и/или обучить компактную переработку той же схемы на современных `PyTorch` + `Python 3.10+`, если окружение `Python 3.7 / CUDA 11.3` окажется несовместимо с текущим сервером.
2. **Ориентир по QD / разнообразию под ограничениями:** **pyribs (`MAP-Elites`)** (`MIT`, живой репозиторий) с локальным проверяемым оценщиком вместо тяжёлого `InFraRed`/Radiance.
3. **Сравнительный ориентир «план → растровый фасад»:** **ArchAI 2.0** (если выдадут скрипты по академическому запросу) — **только как отдельная ветка с оговоркой о несопоставимости F1**.
4. **Запасной вариант при недоступности чужого кода (GEPMA, Pro-DG, ARCH-Elites):** внутренние сильные базовые подходы проекта из `openspec/specs/evaluation/spec.md` — правило GenPlan, LLM без дообучения, растр + векторизатор (`EvoVec` / `vtracer`), плюс собственная абляция `NSGA-II`/`MAP-Elites` поверх `FacadeBench` и локальной модели диффузного света (`docs/research/dp-smc-formalism.md`).

---

## 6. Преимущества, общие входы, измерители и условия проигрыша

| Перспективное преимущество | Общий вход | Измеритель | Сильный соперник | Условие проигрыша |
|---|---|---|---|---|
| **1. Согласованные векторные фасады со всех сторон дома** | Один и тот же SVG-план + текстовое описание (на одном сплите, без `TEST` в настройке) | Доля `valid`, `geometry`, `plan` (общий знаменатель + срез `common-valid`, 95 % bootstrap ДИ по домам) | LLM без дообучения с жёсткой схемой; пересобранный `LayoutDM`-подобный генератор по стенам | Проигрываем, если доля `valid` или `geometry` статистически не выше соперника при сопоставимом бюджете попыток |
| **2. Почти идеальное соблюдение заданных проёмов и запретных зон плана** | Одинаковые планы режима 2 с известными запретными зонами 1-го этажа | `task_openings`, отсутствие окон модели в запретных зонах (`FacadeBench 0.2.1`) | Правило GenPlan (в части проёмов) и постобработка/ремонт раскладки | Проигрываем, если после привязки к сетке теряются проёмы плана или появляются окна в запретных зонах |
| **3. Разнообразие допустимых вариантов без коллапса в один шаблон** | Один дом и фиксированный бюджет $N$ попыток ($N=3,4,8$) | Число попарно различных полных решений при фиксированном пороге расстояния + Diversity Score (аналог BC-Diffusion / DPP) | Независимая выборка того же генератора при том же $N$; `MAP-Elites` (`pyribs`) | Проигрываем, если при равном $N$ число уникальных валидных решений не превышает независимую выборку или `MAP-Elites` |
| **4. Учёт контекста: диффузный свет и соседняя застройка (интервальная проверка)** | Один план и одинаковая геометрия соседа с интервалом высоты `[h_min, h_max]` | Статусы `PASS`/`FAIL`/`QUERY` из `dp-smc-formalism.md` (только диффузный свет пасмурного неба) | Обычный жёсткий фильтр по одной номинальной высоте соседа | Проигрываем, если на контрольных сценариях с неопределённой высотой интервальный статус не выявляет неоднозначность или даёт ложный `PASS` |
| **5. Приватность (визуальная экспозиция к соседям)** | План + координаты окон соседнего здания | Геометрический индекс видимости/экспозиции (ориентир — Zheng et al. 2021) | Простой эвристический сдвиг подоконника/вычета прямых линий видимости | Проигрываем, если метрика приватности не отделяет конфликты «окно в окно» или ухудшает свет ниже порога без предупреждения |

**Правило против некорректного сведения:** разные определения **F1** (`micro F1` колонок в ArchAI 2.0 vs `F1` прямоугольников по IoU 0,50/0,75 в `FacadeBench`) и разные выборки (ArchDaily vs Rico/PubLayNet vs `stroim.дом.рф` vs Solar Decathlon) **не сводятся в общий рейтинг**.

---

## 7. Журнал поисковых запросов (для воспроизведения)

Дата прогона: 2026-12-30.

1. Веб-поиск:
   - `"ARCH-Elites" facade OR architecture OR generative design paper arxiv github`
   - `"WroFacade" dataset OR facade generation paper github license`
   - `"ArchAI 2.0" OR "10.3390/buildings16214279" OR "2075-5309/16/21/4279" facade generation plan`
   - `"LayoutDM" "2303.08137" Inoue CVPR 2023 code license weights datasets metrics FID mIoU alignment overlap`
   - `"GEPMA" "10.1016/j.jobe.2025.112481" OR "graph-enabled parametric modeling" facade layout github code data`
   - `facade window layout generation daylight privacy neighbor building optimization paper arxiv OR scienceirect 2023 2024 2025 2026`
   - `"quality diversity" OR "MAP-Elites" OR "DPP" facade OR floorplan OR architectural layout generation paper arxiv`
   - `"FactorDLM" OR "2609.32900" OR "2609.35609" OR "2609.35924" OR "2605.09749" OR "2503.09790" OR "2610.04938"`
   - `"WroFacade" OR "neofacade" Wroclaw townhouse facade paper DOI arxiv github`
   - `"ARCH-Elites: Quality-Diversity for Urban Design" arxiv ID metrics Boston InFraRed MAP-Elites`
   - `"buildings16214279" OR "ArchAI 2.0" "micro F1" OR "Chamfer" OR "Edge IoU" OR "SSIM" OR "ArchDaily"`
   - `"visual privacy" window placement OR facade optimization "daylight" building DOI OR arxiv`
   - `"Determinantal Point Process" OR "DPP" generative "layout" OR "architecture" OR "floorplan" OR "design" diversity arxiv`
2. API-проверки первоисточников:
   - `https://export.arxiv.org/api/query?id_list=2104.08774,2303.08137,1902.00703,2602.02323`
   - `https://export.arxiv.org/api/query?id_list=2204.03822`
   - `https://api.openalex.org/works/https://doi.org/{10.1016/j.jobe.2025.112481,10.1016/j.enbuild.2020.109849,10.37190/arc240408,10.3390/buildings16214279,10.3390/buildings11070272,10.3390/buildings16020351,10.26868/30680611.2026.1363,10.14428/esann/2026.es2026-75}`
   - `https://api.openalex.org/works?search=visual+privacy+daylight+facade+window+neighboring+building&per-page=5`
   - `https://api.openalex.org/works?search=Facade+Unfolding+GANs+daylight+autonomy&per-page=3`
   - `https://api.openalex.org/works?search=GDPP+Learning+Diverse+Generations+Using+Determinantal+Point+Process&per-page=1`
   - `https://api.openalex.org/works?search=PaDGAN+Generating+Diverse+Designs+with+Multivariate+Performance+Enhancement&per-page=1`
   - `https://api.github.com/repos/CyberAgentAILab/layout-dm`
   - `https://api.github.com/repos/icaros-usc/pyribs`
   - `https://api.github.com/repos/Tenements-facades-project/wrofacade`
   - `https://api.github.com/search/repositories?q=WroFacade+OR+neofacade+facade`
   - `curl -sIL https://github.com/CyberAgentAILab/layout-dm/releases/download/v1.0.0/layoutdm_starter.zip`
3. История репозитория:
   - `git show 01703520:docs/generation-study/cards.tsv` (105 карточек без заголовка; 106 строк с заголовком, включая `O`, `N`, `D`, `R`, `X`).

---

## 8. Непроверенные вопросы для дня 2

1. Дозаполнить численные таблицы и вычислительный бюджет из полных PDF `MAP-Elites under constraints` (`1902.00703v4`), `DiversiTree` (`2204.03822v3`) и время обучения `LayoutDM` (`2303.08137v1`). Для `LayoutDM` и `ARCH-Elites` основные таблицы и параметры уже перенесены из PDF.
2. Проверить полный текст OA-статей по свету и приватности (`10.3390/buildings16020351`, `10.3390/buildings11070272`, `10.26868/30680611.2026.1363`) и вынести точные формулы метрик видимости/приватности.
3. Найти верный DOI для **Pilechiha & Mahdavinejad (2020)** (*Energy and Buildings*) — для **GDPP** первичный URL PMLR уже закрыт.
4. Решить, нужен ли запрос академического доступа к полному тексту `GEPMA` и скриптам оценки `ArchAI 2.0` (только через хозяина).
5. Уточнить совместимость `LayoutDM` (`Python 3.7 / torch 1.10.2+cu113`) с текущим окружением либо зафиксировать план минимального перепорта на `PyTorch` актуальной версии.
6. Проверить карточку и лицензию датасета `neofacade` (Kaggle) и решить, нужен ли он вообще (городские исторические фасады vs ИЖС).
