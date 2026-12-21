# Как повторить выпуск 3.3

Из корня проекта в окружении с зависимостями генерации, PyTorch и тестов. Образцы создаются локально. Каталоги назначения должны быть новыми. Скрипт не загружает веса, не обращается к API, не открывает каталоги других выборок и не обучает модели.

```sh
mkdir -p tmp
out=$(mktemp -d tmp/gf33-repeat-XXXXXX)
python3 -m tools.hybrid.fresh.pilot33 "$out/a" --workers 4
python3 -m tools.hybrid.fresh.pilot33 "$out/a" --verify
python3 -m tools.hybrid.fresh.pilot33 "$out/b" --workers 3
python3 -m tools.hybrid.fresh.compare33 "$out/a" "$out/b"
python3 -m http.server 8838 --bind 127.0.0.1 --directory "$out/a"
```

[Проверено по коду] Сначала пишется служебная папка рядом с выпуском, например `.a.work`. Если остановили расчёт, повторить ту же команду с тем же кодом. Сборщик сверит настройки, ревизию и содержимое уже принятых домов. В готовую папку перезапись запрещена. `--count 4 --workers 1` даёт короткий контроль, при малом числе примеров допустима пустая часть. `--verify` проверяет файлы по локальным SHA-256 и сравнивает каждый с ZIP. Для проверки полученного извне архива отдельно сопоставить его SHA-256 с опубликованным в отчёте. Опись внутри комплекта не является цифровой подписью.

## Что лежит в каталоге

| Файл | Содержание |
|---|---|
| `settings.json` | Ревизия, отпечаток исходников и настроек, версии, профиль, диапазон seed |
| `rows.json`, `rejected.json` | Идентификаторы, происхождение, разбиение, ключи семейства, измерения, первая причина отказа |
| `projects/<id>/plan.svg` | Вход препроцессора в формате GenPlan, созданный Python-генератором |
| `projects/<id>/facades.svg`, `house.json` | Лист без размерных подписей и геометрия для смотрелки |
| `synthetic/<id>.json` | Sample с метрическим планом, общими параметрами, всеми стенами, проёмами и зонами |
| `train.jsonl`, `val.jsonl` | Русский запрос и целевой ответ шага 1 в формате чата |
| `synthetic/_tokens.npz`, `_tokens.json`, `_manifest.json` | Массивы шага 4, их опись и опись домов |
| `report.json`, `checks.json` | Статистика и контрольные суммы |
| `index.html`, `pilot.zip` | Каталог через HTTP и архив всех данных с описью |

Для шага 4 задавать `cfg.data.paths.samples_dir` равным папке с `index.html`. Загрузчик `fit.load(Source.SYNTHETIC, cfg)` сам добавит `synthetic`. Два режима и части одного дома сверяются по общему идентификатору, `parts.house_of` убирает суффикс этажности. В сравнении повторов учитывается содержимое распакованного архива. Даты, идентификатор коммита и заголовки ZIP могут отличаться. Отпечаток исходников и параметры должны совпасть.

## Проверки

```sh
python3 -m pytest -q tests/unit/test_pilot33*.py tests/unit/test_compare33.py tests/unit/test_bridge32.py
python3 -m pytest -q tests/unit/test_tokens.py tests/unit/test_constraints.py tests/unit/test_synthetic.py tests/unit/test_synthetic_roofs.py tests/unit/test_synthetic_contours.py
python3 tools/spec_check.py
```
