# GenFacade

Генерация векторных чертежей фасадов зданий по векторному плану и текстовому описанию.

Выпускная квалификационная работа, Университет ИТМО.
Тема: «Разработка метода генерации векторных чертежей фасадов зданий».

```
вход:   текстовое описание + план дома (SVG GenPlan или растр PNG/JPG)
выход:  все фасады — цветной векторный чертёж (SVG + JSON), лист АР A3 (PDF),
        объёмный 3D-дом, IFC4 для BIM и DXF для CAD
режимы: 1 · глухой куб (окна ставит модель) · 2 · окна из плана (модель достраивает)
```

Схема модуля — [docs/assets/facade-modules.png](docs/assets/facade-modules.png),
требования — [openspec/](openspec/README.md).

В отличие от растровой генерации, результат должен оставаться **чертежом**:
сохранять геометрическую структуру, повторяемость элементов и выравнивание,
и допускать последующее редактирование в векторном редакторе или CAD.

## Возможности

- **12 архитектурных стилей** — классика, модерн, скандинавский, барнхаус, шале, русский,
  русское дерево, американский, craftsman, прерии, средиземноморский, английский. Стиль
  задаёт крышу, свесы, материалы, переплёты и декор, а палитра 60-30-10 варьируется в OKLCH
  и отбирается по цветовой гармонии (`genfacade/color_harmony.py`).
- **Лист фасадов** — карточка на сторону у прямоугольного дома, четыре цельных ортографических
  вида у Г-/П-/Т-контура по ГОСТ 21.501: оси, отметки, размерные цепочки, крыша одной проекцией.
- **Полный чертёж АР** — лист A3 по ГОСТ 21.501: марки проёмов, выноски отделки, ведомости
  (Форма 9, отделка, КЕО/WWR) и основная надпись; векторный PDF печатает системный Chrome.
- **Объёмный 3D-дом** — стены, проёмы с откосами глубиной по материалу стены, окна и двери
  с переплётом, кровля, трубы, навесы и террасы по стилю (4 вида колонн, 4 вида перил, настил).
- **Экспорт** — IFC4 для BIM (`genfacade ifc`), DXF R2010 для CAD (`genfacade dxf`) и PNG-превью.
- **GenFacade Studio** — продуктовый сайт: `genfacade serve --studio`, вкладки «3D-модель»,
  «Чертёж АР», «Пайплайн» и выгрузки PDF, IFC, DXF, SVG и CSV.
- **Оценка** — метрики одной командой, базовые подходы, цветовая гармония OKLCH и слепой опыт
  с оценками людей 2AFC (`/study`).

## Установка

В новом worktree BB скрипт `.bb-env-setup.sh` ставит git-хуки и зависимости разработки
в `.venv` этого дерева. Перед работой выполните `. .venv/bin/activate`. На прикреплённом
checkout скрипт можно вызвать вручную командой `sh .bb-env-setup.sh`. Для Codex включите
доверие к этому worktree и подтвердите проектные хуки через `/hooks`, если клиент их
пометил как новые. Для OpenCode выбирайте режим `accept-edits`.

### Установка и первый запуск

Для разработки и запуска без весов достаточно `.[dev]`. Для релизных моделей
добавьте зависимости из раздела [Запуск с весами](#запуск-с-весами).

```
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"      # код, тесты, линтер
.venv/bin/pip install -e ".[dev,train]" # + torch, для обучения
.venv/bin/pip install -r tools/requirements.txt   # скрипты процесса: pyyaml, git-cliff
sh tools/install_hooks.sh                         # git-хуки и `git ticket <номер>`
python3 tools/secret_scan.py install              # gitleaks закреплённой версии для хука
sh tools/check.sh       # все проверки: ruff, pytest, спеки OpenSpec, сверка с источником,
                        # контекст, копипаста (нужен Node)

.venv/bin/genfacade run tests/fixtures/simple_house.svg \
    -t "A simple one-storey house" -m with_openings   # план + описание → фасады
.venv/bin/genfacade run план.png -t "…"               # растровый план PNG/JPG → векторизация
.venv/bin/genfacade -c мои/ run tests/fixtures/simple_house.svg -t "…"  # со своими настройками
.venv/bin/genfacade serve                                            # смотрелка: http://127.0.0.1:8000
.venv/bin/genfacade serve --studio                                   # GenFacade Studio
.venv/bin/genfacade dxf outputs/runs/<id>                            # лист → DXF для CAD
.venv/bin/genfacade ifc outputs/runs/<id>                            # дом → IFC4 для BIM
```

### Запуск с весами

В активном окружении проекта выберите одну команду для своей машины.

```bash
.venv/bin/python -m pip install -e ".[models]"       # CPU
.venv/bin/python -m pip install -e ".[models-cuda]"  # NVIDIA с CUDA и 4-битным NF4
```

Запускайте из корня репозитория.

```bash
.venv/bin/python tools/download_models.py
.venv/bin/genfacade run tests/fixtures/simple_house.svg -t "Двухэтажный дом"
```

[Релиз models-v1.0](https://github.com/NikonFlex/gen-facade/releases/tag/models-v1.0)
содержит адаптер шага 1 и GPT шага 4. При первом запросе с текстом Transformers
скачает [базовую Qwen3-4B-Instruct-2507](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507)
в кеш Hugging Face. Нужны интернет и место для весов базы (около 8 ГБ по
[индексу тензоров](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507/blob/main/model.safetensors.index.json)).
На CPU база загружается без 4-битного квантования. Проверьте в `meta.json` прогона
значения `step1_model` (`qlora-v3`) и `layout.model` (`data/models/layout/model.pt`).

Чтобы запустить только обученный шаг 4 с правилами на шаге 1, достаточно `.[dev,train]`
и скачанного релиза. Пустая переменная отключает автопоиск адаптера для этой команды.

```bash
GENFACADE_STEP1_ADAPTER="" .venv/bin/genfacade run tests/fixtures/simple_house.svg -t "Двухэтажный дом"
```

PDF листа АР, IFC и DXF отдаёт также смотрелка: кнопки выгрузки у прогона. PDF печатает
системный Chrome (или chromium от Playwright) без растеризации.

## Смотрелки

**GenFacade Studio** — продуктовый сайт: `genfacade serve --studio` → http://127.0.0.1:8000.
На главной «План + описание» и готовые проекты; у проекта вкладки «3D-модель» (презентация,
технический вид, BIM-слои IFC), «Чертёж АР» и «Пайплайн», выгрузки PDF, IFC, DXF, SVG и CSV
и «Переодеть дом» в один клик без смещения геометрии.

**Инженерная смотрелка** — `genfacade serve`: главная, прогон на весь экран (шаги 1–6,
чертёж со слоями — запретные зоны и нарушения на шагах 4–5, карточка элемента при наведении,
вход прогона с перезапуском), «Дом», «Новый дом», «Каталог», «Данные», «Правила», разметка
(`/markup`), слепая проверка листов (`/review`) и опыт с оценками людей (`/study`, если собран
`outputs/study`). Esc или «назад» в браузере — на главную. Каждый прогон — папка с трассой
шагов в `outputs/runs/`.

Для автоматизированного прохода по смотрелке есть [Braille](braille/README.md).

![Смотрелка прогонов](docs/assets/viewer.png)

Настройки по умолчанию — [genfacade/config/](genfacade/config/): библиотека материалов,
12 стилей, размеры и стиль листа. Своя папка с любыми из этих файлов переопределяет их.

## Статус

**Декабрь 2026 — сквозной конвейер работает на реальных домах.** `genfacade run` проходит
шаги 1–6 в обоих режимах и пишет трассу каждого шага; не прошло валидатор — генерирует заново.
Вход — SVG-план GenPlan или растровый план PNG/JPG, который векторизуется своим кодом.

Что уже сделано:

- **конвейер:** параметры дома из текста, препроцессор плана (стороны, проёмы, запретные зоны,
  заделанные разрывы), развёртка, раскладка стен, привязка к сетке этажей и осей с валидатором,
  лист фасадов; валидатор ловит окно плана, в которое упирается внутренняя стена (дефект GenPlan)
- **стили:** 12 архитектурных стилей в `genfacade/config/styles.toml` задают согласованные
  крышу, свесы, материалы, переплёты, декор и палитру 60-30-10; темы-якоря палитры варьируются
  в OKLCH и отбираются по `color_harmony.py`
- **лист фасадов:** карточка на сторону у прямоугольного дома, четыре цельных ортографических
  вида у Г-/П-/Т-контура по ГОСТ 21.501; оси, отметки, размерные цепочки, крыши частей одной
  проекцией; крыльцо, навес, труба, водосток, мансардные и слуховые окна
- **чертёж АР:** лист A3 по ГОСТ 21.501 с марками проёмов, выносками отделки, ведомостями
  (Форма 9, отделка, КЕО/WWR), штампом и векторным PDF
- **3D:** объёмный дом для просмотра — проёмы с откосами глубиной по материалу стены, окна
  и двери с переплётом, кровля, террасы по стилю; просмотр «презентация», «технический»,
  «BIM-слои»
- **экспорт:** IFC4 для BIM, DXF R2010 для CAD, PNG-превью; листы и трасса — SVG + JSON
- **модели:** шаг 1 — обученная 4-bit QLoRA на базе `Qwen3-4B-Instruct-2507` (текст → `HouseSpec` /
  `Step1Response`, при отсутствии адаптера — стаб); шаг 4 — обученный `GPT-10.8M` на дискретных
  токенах со стражем (`data/models/layout/model.pt`), иначе стаб. Веса выложены в релизе
  [`models-v1.0`](https://github.com/NikonFlex/gen-facade/releases/tag/models-v1.0), [установка и запуск](#запуск-с-весами).
- **данные и оценка:** 146 размеченных реальных домов (калибровка на `train`/`val` 82 домах,
  замороженный тест — 64 дома), 4 088 карточек строим.дом.рф, синтетика, BuildingNet v1;
  метрики одной командой, базовые подходы, цветовая гармония OKLCH и слепой опыт 2AFC (`/study`)
- **процесс:** постановка согласована с научруками и сведена в спеки; схему и состав данных
  отправили 29.09 — Егор: суть верная, схему просил упростить; разобраны код GenPlan
  (формат плана, генерация) и Facades-3D

В работе: многоквартирные дома и шаг 7 — окна из фасадов в 3D-конвертер GenPlan вместе с Егором.
Вход 3D-моделью `.obj` (и экспорт текстурированного `.obj + .mtl`) уже встроен в CLI и Studio.

## Документация

| Документ | Содержание |
|---|---|
| [openspec/](openspec/README.md) | **Требования: постановка, вход, представление, метод, данные, оценка, стыковка** |
| [docs/plan.md](docs/plan.md) | План работы для научруков — снимок 28.09 |
| [docs/statement.md](docs/statement.md) | Постановка до 28.09 — история; актуальное в openspec/ |
| [docs/datasets.md](docs/datasets.md) | Датасеты фасадов, разбор формата CMP |
| [docs/methods.md](docs/methods.md) | Подходы к генерации и векторизации |
| [docs/lab-repos.md](docs/lab-repos.md) | Что уже есть в CTLab-ITMO |
| [docs/papers.md](docs/papers.md) | Литература |
| [docs/metrics.md](docs/metrics.md) | Метрики и проверки корректности |
| [docs/metrics-results.md](docs/metrics-results.md) | Что показали метрики и замеры |
| [docs/styles-research.md](docs/styles-research.md) | 12 архитектурных стилей: источники, палитры 60-30-10, критерии |
| [docs/facade-drawing-research.md](docs/facade-drawing-research.md) | ГОСТ 21.501 и аудит 2D-листа |
| [docs/decisions.md](docs/decisions.md) | Журнал решений |

Правила работы над проектом — [AGENTS.md](AGENTS.md) (для Claude Code ещё [CLAUDE.md](CLAUDE.md)),
почему они такие — [docs/WHY.md](docs/WHY.md). Исходная постановка от руководителя —
[docs/incoming/](docs/incoming/README.md). Порядок работы с требованиями —
[docs/shared/SDD.md](docs/shared/SDD.md), статус требований —
[таблица](docs/shared/product/Таблица%20требований.md).

## Как идёт работа

Процесс — из шаблона [agent-project-template](https://github.com/NikonFlex/agent-project-template)
(переведено 07.10.2026, gf#74; на процесс SDD — 13.10.2026, gf#116).

```
документ от научруков → docs/incoming/ (как есть) + строка в «Источники и старшинство»
  → требование в openspec/specs/ со строкой источника; сверка в обе стороны (source_check)
просьба хозяина → задача (docs/tasks/draft → backlog.py new) → ветка 12-имя + git ticket 12
  → код по спеке → коммит feat(<спека>): … → PR «Implements gf#12» → CI → GitHub сливает
находки по ходу → низ файла задачи; общее → docs/*.md; выбор → docs/decisions.md
урок → /journal → INSIGHTS.md (читается перед нетривиальной работой)
```

После клона — `sh tools/install_hooks.sh`: git-хуки `pre-commit` (ключи в индексе — gitleaks,
`tools/check.sh --quick`) и `commit-msg` (заголовок по Conventional Commits, номер задачи из
`git ticket`). Общие правила для Claude Code, Codex и Cursor — `AGENTS.md`, правила по темам —
`docs/agents/` (копии в `.claude/rules/`, `.cursor/rules/`), сторожа команд —
`.agents/guards/`. Навыки Claude Code — `/catchup`, `/task`, `/accept`, `/journal`,
`/contradictions`, `/fpsr`, `/inbox`, `/to-supervisors`. Состояние обвязки —
`python3 tools/harness.py`; выпуск версии — Actions → `release` (`cliff.toml`).

### Telegram: переписка во входящие

Переписка с научруками идёт в Telegram. Её пересылают пачкой в тему «Входящие» своей группы.
Бот забирает новое в буфер, это ветка `tg-inbox`: раз в час и по запросу `/inbox` (Action
[tg-pull](.github/workflows/tg-pull.yml), скрипт [tools/tg_inbox.py](tools/tg_inbox.py), gf#82).
`/inbox` в Claude Code собирает новое сейчас, выгружает его в `docs/incoming/`
([tools/tg_export.py](tools/tg_export.py)), разбирает по спекам и пишет итог в тему «Разбор» (gf#83).
Сообщение научрукам — `/to-supervisors`, только по просьбе: собираем вопросы, доделываем
вместе, в тему «Вопросы научрукам» оно уходит по «отправь».
События репозитория идут в тему «Задачи и PR»: новая и закрытая задача (с итогом «Что
установлено»), PR открыт и слит, красный CI на `main` (Action
[tg-notify](.github/workflows/tg-notify.yml), текст — [tools/tg_notify.py](tools/tg_notify.py),
gf#84).
Когда Claude закончил долгий ход (дольше `min_minutes` из [.claude/ping.json](.claude/ping.json))
или ждёт разрешения — пинг в тему «Claude» (хуки в `.claude/settings.json`,
[tools/tg_ping.py](tools/tg_ping.py), gf#92); номер темы — `TELEGRAM_THREAD_CLAUDE` в `.env`.

Настройка, один раз:

1. В @BotFather — `/newbot`, токен — в `.env` как `TELEGRAM_BOT_TOKEN`.
2. Группа только для себя и бота, с включёнными темами. Темы: Входящие, Разбор, Вопросы
   научрукам, Задачи и PR, Результаты. Бот — админ группы: иначе он видит только команды.
3. Написать что-нибудь в каждую тему и выполнить `python3 tools/tg_inbox.py discover`:
   он печатает id группы, номера тем и id отправителей. Записать их в `.env`:
   `TELEGRAM_CHAT_ID`, `TELEGRAM_OWNER_ID` (свой id) и
   `TELEGRAM_THREAD_{INBOX,ANALYSIS,QUESTIONS,TASKS,RESULTS,CLAUDE}`.
4. Проба: `python3 tools/tg_inbox.py send --topic inbox --file <текст>` — сообщение
   в теме; `--thread 999999` должен дать отказ 400. Файл документом — `send-file --topic results
   --file <файл> [--caption <подпись>]`: так агент шлёт таблицы и сводки в «Результаты» (gf#159).
5. Секреты репозитория (Settings → Secrets → Actions) с теми же именами: для сбора
   нужны `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `TELEGRAM_OWNER_ID`, `TELEGRAM_THREAD_INBOX`,
   для уведомлений ещё `TELEGRAM_THREAD_TASKS`.

## Связанные проекты лаборатории

- [GenPlan](https://github.com/CTLab-ITMO/GenPlan) — генерация векторных планов частных домов и 3D
- [Facades-3D](https://github.com/CTLab-ITMO/Facades-3D) — генерация 3D-зданий с экстерьером
- [VGLib](https://github.com/CTLab-ITMO/VGLib) — методы векторной графики, в том числе EvoVec
- [Text2SVG](https://github.com/CTLab-ITMO/Text2SVG) — генерация SVG по тексту

## Структура

Как устроен код и в каком порядке пишется — [docs/dev-plan.md](docs/dev-plan.md).

```
genfacade/ пакет фасадного модуля
openspec/  требования — единственный источник; карта источника, пути
docs/      база знаний, входящие, задачи, журнал, процесс (shared/), правила агентов (agents/)
tools/     процесс (бэклог, check.sh, приборы спек и контекста, хуки) и парсеры датасетов
tests/     тесты: unit/ по модулям, acceptance/ по требованиям спек; scenarios/ — раннер
materials/ чужие документы (вне git, опись в README)
data/      датасеты, не версионируется
```
