# gf#861 · Как воспроизвести пилот

[Проверено 23.12.2026] База дерева `756138c93fcf7812e9b4e2210515b58394b363b0`. Использованы Node 22.23.3, Python 3.12, NumPy 2.5.2, PyTorch 2.14.1+cpu и Transformers 4.57.6. Версии сняты в окружении запуска. Все команды выполняются из корня исследовательского дерева. Ключей и обращения к модельному API нет.

* [Метод и критерии до измерений](protocol.md) и [контракт программы](contract.md).
* [Панель без готовых окон](frozen/panel.json), [журнал отсечения](frozen/contours.json), [исходный манифест](frozen/freeze.json) и [дополнительный аудит Exam](frozen/exam.json).
* [Движок](../../../tools/hybrid/gf861/engine/index.mjs), [грамматика](../../../tools/hybrid/gf861/grammar.mjs), [поиск](../../../tools/hybrid/gf861/search.mjs), [оценка и отбор](../../../tools/hybrid/gf861/judge.mjs).

## Входы и повтор

Рабочий каталог результатов — `outputs/gf861`. Движок использует библиотеку Студии из `/root/dev/gen-facade-30/tmp/gf31/site`. Оригинальные карточки для проверки декора лежат в `/root/dev/gen-facade-30/tmp/gf37/ready/source/houses`. Для упаковщика путь можно переопределить через `GF861_REFERENCES`. Файл `GF861_STUDIO` можно взять из распакованного архива витрины. Встроенный редактор сохраняет исторический заголовок GenFacade 3.1. Его файл байт в байт совпадает с `gf37/ready/source/studio/index.html`, SHA-256 `97b9f4d300deebe2a7f502efcdf450d57ef3a82144d7b5a849f26c5a9d6387cb`.

~~~sh
export PATH=/root/dev/gen-facade/.venv/bin:$PATH
export GF37_FINAL=1 HF_HUB_OFFLINE=1 OPENBLAS_NUM_THREADS=1
export GF861_STUDIO=/root/dev/gen-facade-30/tmp/gf37/ready/source/studio/index.html
R=outputs/gf861
mkdir -p "$R"
~~~

В чистом каталоге нужны `panel.json`, `contours.json` и папка `predictions` с восемью ответами на дом. Все входы для повтора, включая [192 записи Qwen](frozen/predictions.json), есть в `docs/hybrid/gf861/frozen`. В архиве измерений также лежат эталонные `raw`. Для повтора с проверкой байтов их сохраняют на месте. Новый расчёт без исходных ответов выполняют в отдельном чистом дереве командой `node tools/hybrid/gf861/run.mjs live` после проверки входов. Нужен локальный снимок Qwen из протокола. В режиме live существующие записи используются для возобновления с места остановки. Повтор с записанными логитами не загружает модель.

~~~sh
cp -n docs/hybrid/gf861/frozen/{panel,contours}.json "$R/"
python3 - <<'PYTHON'
import json
from pathlib import Path
target = Path("outputs/gf861/predictions")
target.mkdir(exist_ok=True)
data = json.loads(Path("docs/hybrid/gf861/frozen/predictions.json").read_bytes())
assert len(data) == 192
for key, value in data.items():
    path = target / (key + ".json")
    if path.exists():
        assert json.loads(path.read_bytes()) == value
    else:
        path.write_text(json.dumps(value, ensure_ascii=False) + "\n")
PYTHON
python3 -m tools.hybrid.gf861.audit.seal > "$R/verified.json"
if [ ! -e "$R/freeze.json" ]; then cp "$R/verified.json" "$R/freeze.json"; fi
cmp "$R/verified.json" "$R/freeze.json"
node tools/hybrid/gf861/run.mjs replay
node tools/hybrid/gf861/analysis/changes.mjs > "$R/changes.json"
python3 -m tools.hybrid.gf861.analysis.report
cmp "$R/summary.json" docs/hybrid/gf861/summary.json
node tools/hybrid/gf861/audit/evidence.mjs > "$R/diagnostic.json"
cmp "$R/diagnostic.json" docs/hybrid/gf861/diagnostic.json
node tools/hybrid/gf861/gallery/build.mjs "$R"
~~~

[Проверено] Манифест исходного измерения имеет SHA-256 `1f762a8d7f3385059bbe038d646c47e80fb18fed2f9d8065570339a6d4a1ab36`. Его хранит [frozen](frozen/freeze.json). Модуль [audit.seal](../../../tools/hybrid/gf861/audit/seal.py) проверяет все 21 хэш исходного замера. Для двух Python-файлов он также умеет восстановить исходное написание импорта NumPy и ссылок на него в памяти перед сверкой. Рабочий манифест конкретной ревизии сравнивается побайтно при каждом запуске. Числа и фильтры методики защищены той же проверкой.

## Независимые проверки

Для регенерации входов потребуются исходные архивы по путям [freeze.py](../../../tools/hybrid/gf861/freeze.py). Состав локального каталога outputs мог пополниться. Предварительный контроль источников сохраняет количества и хэш по путям и вершинам. При расхождении существующая панель не заменяется. Exam проверяется отдельно по действительному пути `input/work/houses`.

~~~sh
node tools/hybrid/gf861/panel.mjs > "$R/proposals.jsonl"
python3 -m tools.hybrid.gf861.freeze
python3 -m tools.hybrid.gf861.audit.exam
node --test --test-concurrency=1 tests/gf861-*.test.mjs
python3 -m pytest -q tests/test_gf861*.py tests/unit/test_code_rules.py -k gf861
ruff check tools/hybrid/gf861 tests/*gf861*.py
~~~

Статический сервер должен раздавать только готовую галерею. В отдельном терминале можно проверить её через установленный системный Playwright. Скрипт проверяет HTTP, распакованный ZIP, две ширины экрана и открытие проектов в Студии. Файл `tests/gf861_browser.py` содержит также тесты искусственных крайних случаев, для реальной серии используется `gf861_live.py`.

~~~sh
/usr/bin/python3 -m http.server 8861 --bind 127.0.0.1 --directory outputs/gf861/gallery
~~~

~~~sh
/usr/bin/python3 tests/gf861_live.py outputs/gf861 http://127.0.0.1:8861/
bb connect expose 8861
~~~

## Что находится в журнале

В `raw/pNN.json` сохранены меню и 16 заданий. В каждом задании есть последовательность списанных слотов, номера рекомендаций и Парето-фронта. Значение `replay=true` на попытке обозначает повтор конкретной детерминированной компиляции. Слот списан полностью. Файл `summary.json` содержит расчёт на уровне дома и тройки из оценки, нижней и верхней границ интервала. Хэш исходного JSON учитывает и завершающий перевод строки. Консольный хэш run.mjs рассчитан перед добавлением перевода строки.

Файл `valid-test.jsonl` содержит только полные решения ветки с обратной связью. В каждой записи сохранены бриф, контекст, план, двери, доступная на момент выбора история, запрос, программа и хэш листа. Все записи имеют метку `test_only`. Для QLoRA нужна новая серия с отсечением близких к тесту контуров до обучения. Повторное обучение на этих данных сделает сравнение недействительным.
