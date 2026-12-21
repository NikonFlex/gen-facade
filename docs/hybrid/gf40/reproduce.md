# Повтор gf#860

[Проверено] Ветка research/gf40. Версия генератора 3.7 из f17cb720. Рабочая папка ночного эксперимента /root/dev/gf40. Интерпретатор Python 3.12 из окружения проекта. Исходная серия защищена контрольной суммой в transfer.py. Измерения по домам в [windows.csv](windows.csv) и [edits.csv](edits.csv), [архив с трассами](https://nikusya-vps--8860.getbb.app/data.zip). В CSV колонка attempts — длина истории предложений, критик добавляет один вызов без предложения. Для seed1 и seed2 на дополнительных сериях меняется обучение, decode_seed остаётся 0. Повторяющиеся строки правила плана на трёх декодированиях идентичны.

## Сохранённые прогоны

[Проверено] Запуски gpu.yml, параметр job. Вторая колонка — номер в NikonFlex/gen-facade. Распаковывать каждый артефакт gf40-ID отдельно в outputs/КАТАЛОГ, например командой ниже. GitHub хранит эти артефакты семь дней. Локальные копии и архив данных доступны отдельно. Архив данных не содержит весов.

| job | ID | каталог | runner |
|---|---:|---|---|
| gf40_transfer | 50919949471 | gpt | mom-gpu |
| gf40_dev | 50921378394 | qdev | mom-gpu |
| gf40_agent | 50922186916 | agent | mom-gpu |
| gf40_vision | 50923200048 | vlm | home-3060 |
| gf40_pairs | 50924413197 | pairs | home-3060 |
| gf40_pipeline | 50925180996 | pipeline | mom-gpu |
| gf40_follow | 50925757436 | follow | mom-gpu |
| gf40_seeds | 50925972467 | seeds | mom-gpu |
| gf40_text | 50926518846 | phrases | mom-gpu |

```bash
gh run download 50919949471 -n gf40-50919949471 -D outputs/gpt
```

[Проверено] Для исторического dev-прогона использовать его ревизию. В последующих версиях изменена инструкция критика. Для контрольных изображений используются PNG из tools/hybrid/gf40/panels. В каждом кадре HouseStage с камерой 0,18 радиана по азимуту, 0,14 по высоте и расстоянием 2,35 радиуса, размер окна 760 × 420. В галерее интерактивная камера другая.

## Дополнительные выборки

[Проверено] Для нового чистого дерева сначала положить выпуск 3.7 с планами в tmp/ready и обеспечить доступ к студии gf31. Ночные пути приведены ниже. На полностью собранном дереве пропустить создание outputs/hold. На ручных данных использован локальный архив от 12 декабря. Код проверяет 15 идентификаторов с меткой val. Новые веса не подменяют модель в продукте.

```bash
export STUDIO31=/root/dev/gen-facade-30/tmp/gf31/site GF37_FINAL=1
dest=outputs/hold
src=tools/hybrid/fresh/arch37
mkdir -p "$dest/pool"
node "$src/controls.mjs" "$dest" 401000 1
sh "$src/parallel.sh" "$src/pool.mjs" "$STUDIO31" "$dest/pool" 401000 1
sh "$src/derive.sh" "$dest"
node "$src/auditFinal.mjs" "$dest"
python3 -m tools.hybrid.fresh.arch37.release encode "$dest"
```

[Проверено] На CPU запускать пакеты по восемь с одним потоком. Повтор первых 16 ответов исходного GPT на manual/val дал точное совпадение последовательностей после смены трёх потоков на один. Для разных устройств тождество сэмплирования не предполагается. Метод generalize сохраняет два входных файла по порядку под именами initial и adapted. Для дополнительных семян их нужно скопировать как seed1 и seed2.

```bash
export OMP_NUM_THREADS=1
manual=../gen-facade/data/samples
base=../gen-facade/data/models/champion-49796572411/train-49796572411/model.pt
for group in manual rotation; do
  src=outputs/hold/work
  if [ "$group" = manual ]; then src=$manual; fi
  python3 -m tools.hybrid.gf40.generalize "$src" "outputs/$group" "$group" "$base" outputs/gpt/series/adapted.pt
  python3 -m tools.hybrid.gf40.generalize "$src" "outputs/seeds/$group" "$group" outputs/seeds/series/seed{1,2}/adapted.pt
  cp "outputs/seeds/$group/initial.json" "outputs/$group/seed1.json"
  cp "outputs/seeds/$group/adapted.json" "outputs/$group/seed2.json"
done
```

## Сборка

[Проверено] Для галереи нужны локальные three.module.js версии r160 и three-license.txt. Входы C заморожены в requests.json. Сборка сверяет каждый запрос с повторно восстановленным листом. Порядок запуска из корня проекта после получения данных следующий.

```bash
python3 -m tools.hybrid.gf40.pack ../gen-facade-hybrid/tmp/hybrid/fresh/viewer
python3 -m tools.hybrid.gf40.visual
python3 -m tools.hybrid.gf40.measure ../gen-facade/data/samples
python3 -m tools.hybrid.gf40.catalogue ../gen-facade/data/samples
python3 -m tools.hybrid.gf40.report
python3 -m tools.hybrid.gf40.pipeline score
python3 -m tools.hybrid.gf40.language score
python3 -m tools.hybrid.gf40.pack
python3 -m pytest -q tests/unit/test_gf40_research.py
python3 -m http.server 8860 --directory outputs/site --bind 127.0.0.1
```

[Проверено] В ночном прогоне после исправления словаря повторно пересчитана только его ветка на перефразировках. Для просмотра с удалённого клиента BB применяется bb connect expose 8860. В основной репозиторий не добавляются веса, исходные планы ручной разметки и сгенерированные страницы.
