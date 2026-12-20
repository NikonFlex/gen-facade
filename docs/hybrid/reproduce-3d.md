# Повтор сборки моделей · gf#783

Только исследовательское дерево. Все команды из /root/dev/gen-facade-hybrid. Для прогона использованы Python из соседнего окружения, ezdxf 1.4.5, NumPy 2.5.2, PyMuPDF 2.3. Сырые проекты и библиотеку в git не включаем. Права и ограничения в [протоколе](new-data.md). В просмотре доступна только директория viewer. Не открывать для раздачи весь tmp.

```bash
export PATH=/root/dev/gen-facade/.venv/bin:$PATH PYTHONPATH=.
D=tmp/hybrid/fresh
mkdir -p "$D/sources" "$D/skr" "$D/viewer"
curl -fL https://codeload.github.com/20vision/house-plans/tar.gz/45652185832bb97ccd45fd67f560263f5b5f962b -o "$D/concepts.tar.gz"
base=https://skr.se/download/18.1adb2f31199a3373631acf
end=%20nybyggnad%20av%20enbostadshus.pdf
curl -fL "${base}12/1759926341294/Planritningar$end" -o "$D/skr/plan.pdf"
curl -fL "${base}15/1759926341514/Fasadritningar$end" -o "$D/skr/facades.pdf"
curl -fL "${base}10/1759926341153/Sektionsritning$end" -o "$D/skr/section.pdf"
curl -fL https://www.ifcwiki.org/images/e/e3/AC20-FZK-Haus.ifc -o "$D/sources/KIT-FZK.ifc"
PYTHONPATH=../gen-facade-ijs/tmp/781/transfer/worklibs:. python -m tools.hybrid.fresh.kit
python -m tools.hybrid.fresh.concepts
python -m tools.hybrid.fresh.volume
PYTHONPATH=../gen-facade-ijs/tmp/781/libs:. python -m tools.hybrid.fresh.skr
PYTHONPATH=../gen-facade-ijs/tmp/781/libs:. python -m tools.hybrid.fresh.rebuild
tiny=https://tinyhousedesign.com/wp-content/uploads/2009
curl -fL "$tiny/03/8x8-tiny-house-plans-v3.pdf" -o "$D/sources/th8x8.pdf"
curl -fL "$tiny/04/8x16-tiny-solar-house-plans-v2.pdf" -o "$D/sources/th8x16.pdf"
PYTHONPATH=../gen-facade-ijs/tmp/781/libs:. python -m tools.hybrid.fresh.framing
python -m tools.hybrid.fresh.carpentry
D=tmp/hybrid/fresh
mkdir -p "$D/lev" "$D/viewer"
curl -fL 'https://drive.usercontent.google.com/download?id=1EaqTmimfty3_MP0DQM6Af9xBnTg855QC&export=download' -o "$D/lev/house2.pdf"
curl -fL 'https://drive.usercontent.google.com/download?id=1AVIZrHP2pBo-1NJE6nInbtEKyqQSUj9h&export=download' -o "$D/lev/house3.pdf"
PYTHONPATH=../gen-facade-ijs/tmp/781/libs:. python -m tools.hybrid.fresh.lev
python -m tools.hybrid.fresh.hip
python -m pytest -q tests/test_fresh_corpus.py
ruff check tools/hybrid/fresh tests/test_fresh_corpus.py
cp tools/hybrid/fresh/{index.html,view.js,roof.js,evidence.js,bim.js} "$D/viewer/"
curl -fL https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js -o "$D/viewer/three.module.js"
curl -fL https://cdn.jsdelivr.net/npm/three@0.160.0/LICENSE -o "$D/viewer/three-license.txt"
sha256sum "$D/viewer"/three*
python -m http.server 18784 --bind 127.0.0.1 --directory "$D/viewer"
```

[проверено] Контрольные суммы локальной копии Three.js r160 под MIT. Модуль 76dea8151bc9352aef3528b4262e249b2604f62543828328db978d060d61a495, лицензия 852e0e8699169bf9f6fdc6bda3e682d078dcbc738b5d33e74df594721bff271d. SHA-256 исходных PDF и архива встроены в извлекатели. На этапе подготовки источников нужно получить ровно эти редакции. При повторном запуске на готовых локальных файлах загрузку и запуск второго сервера пропустить.

[проверено] В tmp/hybrid/fresh сохраняются audit.jsonl (503 записи), skr/observations.json (25 привязок), viewer/skr.json (модель + исходные измерения), viewer/demo.json (два примера). Результат в браузере сверять выбором дома, стороны и проёма. «Проверить окно N2.1» показывает соответствующие участки двух листов. Развёртки S, E, N, W имеют локальную ось слева направо для стоящего снаружи, Z направлена вверх.

## Сравнение F3–F5

После получения kit.json и skr.json выполнить в корне с тем же PATH и PYTHONPATH=. У каждого варианта своя папка в tmp/hybrid/fresh/cases. Четыре варианта — два проекта с двумя трактовками стеклянных дверей. Процесс generate читает только входы blind.json и given.json. Сохранены сырые предложения, причины отсечения и принятые варианты. Метрики и эталон загружает отдельный процесс.

```bash
python -m tools.hybrid.fresh.cases
python -m tools.hybrid.fresh.generate
python -m tools.hybrid.fresh.measure >tmp/hybrid/fresh/measure.log
python -m tools.hybrid.fresh.choose
python -m tools.hybrid.fresh.selection >tmp/hybrid/fresh/selection.log
python -m tools.hybrid.fresh.robust
python -m tools.hybrid.fresh.sensitivity >tmp/hybrid/fresh/sensitivity.log
python -m tools.hybrid.fresh.rooms
python -m tools.hybrid.fresh.room_scores >tmp/hybrid/fresh/room-scores.log
python -m tools.hybrid.fresh.trim
python -m tools.hybrid.fresh.trim_scores >tmp/hybrid/fresh/trim-scores.log
python -m tools.hybrid.fresh.lev_cases
python -c 'from tools.hybrid.fresh.generate import main, DATA; main(DATA.parent / "lev/cases")'
python -c 'from tools.hybrid.fresh.measure import main, DATA; main(DATA.parent / "lev/cases")' >tmp/hybrid/fresh/lev/f5.log
python -m tools.hybrid.fresh.anchors >tmp/hybrid/fresh/hints.log
python -m tools.hybrid.fresh.transfer_audit >tmp/hybrid/fresh/transfer-audit.log
diff -u docs/hybrid/transfer-audit.json tmp/hybrid/fresh/transfer-audit.json
diff -u docs/hybrid/lev-f5.txt tmp/hybrid/fresh/lev/f5.log
diff -u docs/hybrid/hints.json tmp/hybrid/fresh/hints.json
python -m tools.hybrid.fresh.compare
cp tools/hybrid/fresh/{index.html,compare.html,compare.js,elevation.js} tmp/hybrid/fresh/viewer/
```

[проверено] Открыть /compare.html в том же просмотре. В режиме «Окна скрыты» можно показать отсечённые проёмы. Порог задаётся по пересечению и объединению контуров. Два потолка получены разными выборами из общего пула. В SKR доступно переключение на чистый контур рамы. Цифры в файлах *-scores.json, полные привязки в truth.json, ответы по рядам в *-pool.json. Данные оценки не передавать на вход.

[проверено] Для двух проектов TinyHouseDesign.com (2009, CC BY-NC 3.0 US) нужны Shapely с constrained_delaunay_triangles и PyMuPDF. Измерения хранятся в framing.json, сборки в viewer/tiny.json. В списке выбрать проекты 3 и 4, «План», по очереди 1,35 м и 2,60 м. Проверяем число окон в cut_stats, отсутствие низких боковых стен на верхнем срезе и наличие верхнего ряда справа в 8×16. Нажатие на проём показывает замеры и надписи оригинала. Единицы размеров на листах — дюймы.

После concepts выполнить сверку всех строк с архивом и повторить подсчёты. В inventory.json внутри tmp остаются источники отдельных расхождений с номерами стен и размерами пересечений в мм. В git включена только агрегированная сводка.

```bash
python -m tools.hybrid.fresh.inventory >tmp/hybrid/fresh/inventory.log
diff -u docs/hybrid/inventory.json tmp/hybrid/fresh/inventory.log
```

## Два комплекта Jiri Lev, architect

[проверено] Бесплатные ссылки [сайта автора](https://lev.au/plans/) ведут в папки Google Drive. Нужны Tasmanian Homestead.pdf и Tasmanian House 3.pdf, редакции зафиксированы SHA-256 в lev.py. До копирования файлов смотрелки собрать все модели, включая эти две. Сборка и просмотр остаются исследовательскими. Исходные файлы в директорию для просмотра не копировать.

[проверено] По путям /?house=lev2 и /?house=lev3 выбрать план и стороны. У Cottage кнопка «Восток» показывает D101. При выборе двери в карточке ширина разрыва 880 мм, блок 860 мм. На северном виде Homestead слева W01, далее D02 и окна трёх спален. Все координаты относительно пола. Для просмотра измерений см. lev/observations.json, для 3D viewer/lev.json.

[проверено] Для опыта с подсказкой в /compare.html включить «Проёмы заданы», затем выбрать образец. Прямые параметры ?house=lev2&mode=given&hint=W01 и ?house=skr&mode=given&hint=E1.2. Для второго варианта сравнить ошибку с той же подсказкой, выбрав правило «Низ 0,9 м · высота 1,2 м». При смене подсказки состав оцениваемых окон меняется. Файлы hint-trials.json лежат рядом с отдельными входами, контрольные сводки в hints.json. Условные заданные двери на графике не являются прогнозом их высоты.

После anchors можно воспроизвести F5b. Результаты всех выборов с ошибкой и числом применений в local-trials.json каждой папки, компактная сводка в local.json.

```bash
python -m tools.hybrid.fresh.local_hint
diff -u docs/hybrid/local.json tmp/hybrid/fresh/local.json
```

Для F6 и F6b достаточно своего генератора геометрии, numpy и зависимостей модуля оболочки. Команды из корня дерева.

```bash
mkdir -p tmp/hybrid/fresh/viewer
python -m tools.hybrid.fresh.twins
python -m tools.hybrid.fresh.identify
python -m tools.hybrid.fresh.questions
diff -u docs/hybrid/twins.json tmp/hybrid/fresh/twins/summary.json
cp tools/hybrid/fresh/{questions.html,questions.js,compare.html} tmp/hybrid/fresh/viewer/
```

[проверено] В tmp/hybrid/fresh/twins план и ответы разделены. results.json содержит все сравнения, questions.json — деревья. В /questions.html открыть любой проём вручную или нажать «Следующий вопрос». Страница использует только первый план. При произвольном выборе число вопросов может превышать четыре.

Для F7 после получения входов и оценок F3 и F5 по всем четырём проектам выполнить следующие команды.

```bash
python -m tools.hybrid.fresh.formats
python -m tools.hybrid.fresh.format_scores
diff -u docs/hybrid/formats.tsv tmp/hybrid/fresh/formats.tsv
python -m tools.hybrid.fresh.format_view
cp tools/hybrid/fresh/{elevation.js,compare.html,compare.js,formats.js,formats.html} tmp/hybrid/fresh/viewer/
```

[проверено] В /formats.html?home=lev2&vary=Z доступны высоты. Отключение последней галочки возвращает потолок к нулю. В /formats.html?home=skr&method=glazing сравнить лучшую и худшую ничьи. В браузере проверены четыре вида и число отображённых прогнозов в 960 сочетаниях элементов управления, включая повторения при единственном решении. Полные варианты, происхождение и ничьи хранятся в formats.json и format-scores.json каждого проекта. Параметры в tools/hybrid/fresh/formats.toml.

F7b выполняется после F7. Опции каждого ряда пишутся в diversity.json, оценки и индексы по критериям — в diversity-scores.json.

```bash
python -m tools.hybrid.fresh.diversity
python -m tools.hybrid.fresh.diversity_scores
diff -u docs/hybrid/diversity.tsv tmp/hybrid/fresh/diversity.tsv
```

Для карточек F8 нужны собранные модели SKR и Lev. После копирования файлов открыть /screening.html самостоятельно, без предварительного показа результатов. Использовать отдельный профиль браузера для респондента. Просмотр материалов до начала опроса ставит под сомнение независимость первого ответа.

```bash
python -m tools.hybrid.fresh.screening
cp tools/hybrid/fresh/{screening.html,screening.js,panel.mjs} tmp/hybrid/fresh/viewer/
node --test tests/screening.test.mjs
python -m pytest -q tests/test_fresh_corpus.py
```

[проверено] Для офлайн-сопоставления передать выгрузки командой `node tools/hybrid/fresh/panel_report.mjs tmp/hybrid/fresh/answers/*.json`. Файлы ответов не размещать в viewer. Команда проверена на технической записи, отчёт не содержит свободного текста респондента. Учетные записи и сервер сбора отсутствуют. Черновик текущего незавершённого ответа не сохраняется.

## F9 · три собственных IFC OpeningDesign

[проверено] Только для локального разбора. Из [реестра](opening-design.tsv) взять строки с ifc, сохранить по адресу tmp/hybrid/fresh/od/{id}.ifc. Проверка SHA-256 до разбора встроена. Для каждой проекции сохранять соседний файл .credit.json с указанием авторства OpeningDesign и всех участников проекта, ссылкой на ревизию, описанием изменений и CC BY-SA 4.0. Не переносить в viewer. Использованы IfcOpenShell 0.9.0.post1, NumPy, Shapely и Pillow. Первое построение занимает несколько минут.

```bash
export PATH=../gen-facade/.venv/bin:$PATH
export PYTHONPATH=../gen-facade-ijs/tmp/781/transfer/worklibs:.
python -m tools.hybrid.fresh.od_mesh
python -m tools.hybrid.fresh.od_views
python -m tools.hybrid.fresh.od_links
python -m tools.hybrid.fresh.od_rooms
python -m tools.hybrid.fresh.od_audit
```

[проверено] Полный вид, .focus.png и .core.png имеют одинаковую раскладку, но разный масштаб. Отчёт .links.json оставляет все исходные идентификаторы. В .contacts.json хранятся девять проб на каждом вырезе главной группы. В .audit.json есть группы при четырёх допусках и смещение краёв в мм в порядке лево, низ, право, верх. Отдельно строится [общая сводка](opening-audit.json). Никаких IFC в git.

[проверено] Повторная сборка всех трёх сеток F9 в отдельной директории с теми же версиями завершилась с кодом 0. Ключи points, faces, offsets, ids, kinds и source поэлементно совпали через numpy.array_equal. Для F9c в том же окружении после F9b выполнить

```bash
python -m tools.hybrid.fresh.od_voids
python -m tools.hybrid.fresh.od_contact
python -m tools.hybrid.fresh.od_rays
```

[проверено] Файлы .voids.json содержат контуры разности сечений в метрах (WKT) и габариты в мм, .cavities.json — контакты по глубине и высоте, .rays.json — пути лучей в метрах в системе стены. Итоги [по полостям](opening-sections.json) и [по лучам](opening-rays.json). В таблице лучей shared — подмножество cavity. Число лучей в between зависит от горизонтального соседства. Это не число уникальных простенков.

[проверено] После F9c выполнить `python -m tools.hybrid.fresh.od_diagram`. В tmp/hybrid/fresh/od открыть локальный HTML с именем проекта. Сравнить [восемь проёмов](file:///root/dev/gen-facade-hybrid/tmp/hybrid/fresh/od/Lake_Kegonsa_Home.html#1157819-50), [два заполнения одной полости](file:///root/dev/gen-facade-hybrid/tmp/hybrid/fresh/od/Lake_Kegonsa_Home.html#1250793-50) и [смену числа дверных полостей](file:///root/dev/gen-facade-hybrid/tmp/hybrid/fresh/od/Lake_Kegonsa_Home.html#998884-75) на 50 и 75%. В браузере проверены одинаковая шкала на парных диаграммах и попадание в кадр для 31 × 3 сочетаний. Серый фон стены следует фактической границе сечения, белый внутри может означать другой вырез. Приведены только стены с прямой внешней связью. Это не развёртка всего фасада. Авторство и ссылка на исходную ревизию указаны на каждом листе. HTML содержит встроенные SVG, не требует сервера и не публикуется.

[проверено] После F9c в том же окружении получить ведомость уровней .levels.json в tmp/hybrid/fresh/od и [проверки F10](new-data.md). Оракулы используют геометрию ответов и скрытую привязку полостей.

```bash
python -m tools.hybrid.fresh.od_levels
python -m tools.hybrid.fresh.od_plan
python -m tools.hybrid.fresh.od_sheets
```

[проверено] После F10 извлечь обезличенные срезы и рассчитать оценку. .scan.json содержит прямоугольные границы по высоте и полосы без идентификаторов. .scan-key.json с ключами стен и SHA-256 нужен для оценки. Оба файла локальные. [Отчёт](opening-recovery.json) содержит все фазы.

```bash
python -m tools.hybrid.fresh.od_scan
python -m tools.hybrid.fresh.od_strip_scores
```

[проверено] Отдельные контроли F10c и F10d с доступом к сетке. Итоги [по одному сечению](opening-events.json) и [по двум](opening-sweep.json). Использовать окружение F9 с IfcOpenShell.

```bash
python -m tools.hybrid.fresh.od_events
python -m tools.hybrid.fresh.od_sweep
python -m pytest -q tests/test_fresh_corpus.py
```

## F11a · пристройка Vitsippan

[проверено] Требуются базовый SKR и просмотрщик выше. [Опись](skr-site.tsv) фиксирует все 9 файлов. Три базовых файла уже в skr, дополнительные 6 в skr/site. Данные и права описаны в [протоколе](new-data.md). Для проверки имеющихся копий команда ниже сверяет байты до разбора. Измерение выполнено на приложенных в описи версиях.

```bash
export PATH=/root/dev/gen-facade/.venv/bin:$PATH PYTHONPATH=../gen-facade-ijs/tmp/781/libs:.
D=tmp/hybrid/fresh
python - <<'PY'
import csv, hashlib, subprocess
from pathlib import Path
root = Path("tmp/hybrid/fresh/skr")
(root/"site").mkdir(parents=True, exist_ok=True)
for r in csv.DictReader(open("docs/hybrid/skr-site.tsv"), delimiter="\t"):
    key = r["key"]
    folder = root if key in ("plan", "facades", "section") else root/"site"
    file = folder / (key+".pdf")
    data = file.read_bytes() if file.exists() else subprocess.check_output(["curl","-fsSL",r["url"]])
    if hashlib.sha256(data).hexdigest() != r["sha256"]:
        raise ValueError(file)
    if not file.exists():
        file.write_bytes(data)
PY
python -m tools.hybrid.fresh.skr_site
python -m tools.hybrid.fresh.skr_wing
cp tools/hybrid/fresh/{index.html,wing.html,wing.js} "$D/viewer/"
```

[проверено] В браузере открыть /wing.html на том же сервере. Ссылка с главной страницы «Веранда до и после». Поворот доступен в режиме «Объём».

## F12 · локальный пилот предпочтений

[проверено] Из корня дерева. Вымышленные планы в alternatives.toml, размеры в мм. Загрузка других домов не нужна.

```bash
export PATH=/root/dev/gen-facade/.venv/bin:$PATH PYTHONPATH=.
D=tmp/hybrid/fresh
mkdir -p "$D/viewer"
python -m tools.hybrid.fresh.alternatives
cp tools/hybrid/fresh/{pairs.html,pairs.js,pair_views.mjs,assignment.mjs} "$D/viewer/"
node --test tests/{screening,alternatives}.test.mjs
python -m pytest -q tests/test_fresh_corpus.py
```

[проверено] На том же сервере открыть /pairs.html или /pairs.html?task=entry через localhost или HTTPS. Доступ к Web Crypto необходим для проверки файлов. В манифесте pair-files.json имя и SHA-256 для каждого вида. Смена содержимого потребует новой версии, хеша манифеста в pairs.js и отдельного хранения сеансов. Автоматический опрос не запускать. Техническая проверка отчёта есть в tests/alternatives.test.mjs.

Для сохранённых файлов одного задания без демо использовать `node tools/hybrid/fresh/pair_report.mjs путь-к-файлу.json ...` локально. Отчёт идёт в stdout. Указать по одному файлу на место, не смешивать когорты двух заданий. Каталоги с ответами и pair-key.json не класть в viewer. [Порядок разбора](quality.md#пилот-сравнения-допустимых-вариантов-f12).

## F13 · один, три или пять вариантов дома

[проверено] Сначала выполнить F7. Исходные группы F7 сверяются по хешам и общему потолку, отчёты F13 пишутся в docs/hybrid и в каталоги каждого случая.

```bash
export PATH=/root/dev/gen-facade/.venv/bin:$PATH PYTHONPATH=.
for module in shortlist shortlist_scores shortlist_classes strata_scores shortlist_view; do
    python -m "tools.hybrid.fresh.$module" || break
done
cp tools/hybrid/fresh/{formats.html,formats.js,elevation.js} tmp/hybrid/fresh/viewer/
python -m pytest -q tests/test_fresh_corpus.py
```

[проверено] В /formats.html?home=lev3&mode=height&reveal=1 сравнить три карточки по высоте. Затем выбрать в первом списке «Три дома · пропорции». В /formats.html?home=skr&mode=cover&reveal=1 увидеть разницу между первым вариантом и максимумом по трём. [Итоги](shortlist.tsv), [по классам](strata.tsv). Списки, варианты и совместимые способы их получения для каждой папки дома сохраняются в shortlist.json, числа совпадений для всех вариантов в shortlist-scores.json, классы и перестановки в strata.json.

## F14 · независимое обучение на процедурных оконных оболочках

[проверено] Веса сохраняются в tmp/hybrid/fresh/apertures. Первые три команды не требуют чертежей. Для переноса нужны новые примеры и контроли F5, для одинаковых планов — F6.

```bash
export PATH=/root/dev/gen-facade/.venv/bin:$PATH PYTHONPATH=.
python -m tools.hybrid.fresh.apertures
python -m tools.hybrid.fresh.completion
python -m tools.hybrid.fresh.aperture_scores
diff -u docs/hybrid/aperture-training.json tmp/hybrid/fresh/apertures/fit.json
python -m tools.hybrid.fresh.aperture_transfer
python -m tools.hybrid.fresh.aperture_twins
python -m pytest -q tests/test_fresh_learning.py
```

[проверено] В имени метода linear — линейный прогноз, point — сеть на отдельном проёме с признаками подсказки, set — с дополнительным средним по всем проёмам. Число обозначает инициализацию. Суффиксы hint, none и shuffle указывают на показ подсказки, её скрытие и подмену отметками другого дома. Столбец mae включает последующие отказы, сначала усреднение на дом или на запрос. kept_mm — по выжившим отдельным окнам, состав меняется вместе с методом. worst — максимальная средняя ошибка на дом в синтетике или на выбор подсказки в переносе. Пример в поле example — один из худших запросов.

### Проверки F14b и F14c

После F14 и сборки compare.json выполнить из того же каталога

```sh
python -m tools.hybrid.fresh.aperture_limits
python -m tools.hybrid.fresh.width_train
diff -u docs/hybrid/width-training.json tmp/hybrid/fresh/apertures/width/fit.json
python -m tools.hybrid.fresh.width_scores
python -m tools.hybrid.fresh.width_view
cp tools/hybrid/fresh/compare.{html,js} tmp/hybrid/fresh/viewer/
```

[проверено] Для compare.html теперь нужны оба файла compare.json и learning.json. Пример пути после запуска сервера — /compare.html?house=lev2&mode=given&hint=W06&rule=set_14_hint&reject=1. Варианты исходного обучения обозначены set, обнуление трёх производных от ширины признаков на применении — inference, переобучение с тем же преобразованием — masked, перемешивание высот в пределах ряда на обучении — permuted. Суффикс limit означает проекцию, changed считает только изменённые при этой проекции скрытые окна. Для twins каждая строка охватывает все версии одного плана и каждый возможный выбор подсказки. В таблице width-effects.tsv все MAE относятся к результату указанного метода до отбраковки рядов.

### F15 · оконные полости OpeningDesign

После od_levels, обучения F14 и width_train. Нужны только локальные файлы. Сборка выводит численные агрегаты, производную геометрию в общую галерею не копировать.

```bash
python -m tools.hybrid.fresh.od_given
python -m tools.hybrid.fresh.od_predict
python -m tools.hybrid.fresh.od_corridor
python -m tools.hybrid.fresh.od_silhouette
python -m tools.hybrid.fresh.od_geometry_control
python -m pytest -q tests/test_fresh_transfer.py
```

[проверено] У opening-given.json есть контрольные суммы планов и ответов в tmp/hybrid/fresh/od/given. В opening-predictions.tsv binary обозначает замену номера этажа на двоичный признак. В opening-corridor.tsv plane и contour в столбце mode различают привязку к срезу и дополнительное ограничение по стене. В opening-silhouette.tsv ограничение только по срезу и реальной стене. visible, full, retained, checked — совпадение среди видимых, со всеми целями, с отказами при фиксированном знаменателе и обычный F1 с отказами соответственно. Числа после имени относятся к порогу IoU. plane и wall в отдельных числовых столбцах считают нарушения до снятия ряда, одно окно может иметь обе причины. В opening-slack.tsv даны вклады групп в общий retained75 и собственные доли совпадений. В opening-exchange.tsv поля other отражают ожидание для равновероятного чужого окна того же дома. Сопоставлять варианты при одинаковых ограничениях pure или bounded.

### F16 · сверка по несущему слою и заполнению проёмов

[проверено] [Исходники и суммы](freecad-files.tsv), rmavrichev, CC BY-NC-SA 4.0. Только локальный исследовательский разбор. В PDF используются листы 4 и 2. В IFC используется геометрия конкретных групп модели. Привязка по цвету, координатам листа и названиям групп относится только к зафиксированным редакциям. В скачанных ранее файлах проверяются SHA-256 и Git blob. Исходная геометрия и промежуточные сетки остаются в tmp.

```bash
python - <<'PY'
import csv, subprocess
from pathlib import Path
dest = Path("tmp/hybrid/fresh/osarch")
dest.mkdir(parents=True, exist_ok=True)
with open("docs/hybrid/freecad-files.tsv") as f:
    for row in csv.DictReader(f, delimiter="\t"):
        path = dest / row["local"]
        if not path.exists():
            subprocess.run(["curl", "-fLsS", row["source"], "-o", str(path)], check=True)
PY
set -e
dest=tmp/hybrid/fresh/osarch

python -m tools.hybrid.fresh.fc_plans > "$dest/plans.log"
python -m tools.hybrid.fresh.fc_mesh > "$dest/mesh.log"
python -m tools.hybrid.fresh.fc_section > "$dest/section.log"
python -m tools.hybrid.fresh.fc_entry > "$dest/entry.log"
python -m tools.hybrid.fresh.fc_datum > "$dest/datum.log"
python -m pytest -c /dev/null --noconftest -q tests/test_fresh_freecad.py
```

[проверено] freecad-check.json сопоставляет все сочетания на одной высоте. freecad-sections.json сравнивает два способа объединения тел с результатом на плане. freecad-entry.json разделяет ширину блока, видимого контура и вставки. freecad-datum.json даёт остатки по низу и верху в миллиметрах в порядке PDF минус IFC при двух способах привязки листа. header_fraction — доля материала на 1 мм выше нижней границы перемычки в проекции на ширину блока.

### F17a · редактор, независимая проверка

После cases и lev_cases. Входы не содержат целевых отметок. Вторая команда пишет полный журнал проверок вне раздачи, третья перепроверяет его по исходным файлам и пишет компактные итоги.

```bash
set -e
python -m tools.hybrid.fresh.workshop_inputs
node tools/hybrid/fresh/workshop_trials.mjs >tmp/hybrid/fresh/workshop.jsonl
python -m tools.hybrid.fresh.workshop_audit
node --test tests/workshop.test.mjs
python -m pytest -q tests/test_fresh_workshop.py
```

[проверено] В [отчёте](workshop.json) hash — суммы отдельных входов, sha256 — сумма всего потока состояний. runs — число тестовых условий, refused — число отказов в правке (исходная схема сохранена), adjusted — число окон с коррекцией. В bare входит также осознанное отключение оформления. Это повторные проверки одних и тех же входов.

### F17b · мастерская фасадов

После F17a в локальном просмотрщике с Three.js. Первая команда проверяет геометрию, все сохранённые состояния и SVG в Node. Если сервер уже запущен, достаточно скопировать файлы. Нужен безопасный контекст браузера (loopback или HTTPS) для проверки сумм. В тесте DevBrowser следует использовать действующий ID локальной сессии.

```bash
node tools/hybrid/fresh/workshop_geometry.mjs
node --test tests/{workshop,drawing}.test.mjs
cp tools/hybrid/fresh/{workshop.html,workshop.css,drawing.mjs,paper.mjs,workshop.mjs,workshop_ui.mjs,workshop_file.mjs,workshop_scene.mjs,index.html} tmp/hybrid/fresh/viewer/
# При наличии локальной BB browser-automation
bb browser-automation run "$SESSION" --script "$(cat tests/workshop.browser.js)" --timeout 100s --json
```

[проверено] Открыть workshop.html. Выбрать дом, режим и начальное положение. Своё окно можно выбрать на миниатюре, плане, объёмной модели, в блоке «Фасады» или в списке. «План» проецирует проёмы этажа, включая верхние. Низ и верх отсчитываются в миллиметрах от пола. Для проверки отказа задать верх 3300 мм и область «Все окна дома». Разрешить коррекцию по контуру, применить. Выбрать окно с нулевым низом или задать низ 0 и проверить отказ от нижнего наличника. Повторить с изменённой палитрой и кнопкой отмены. JSON содержит хеш входа, действия и контрольный результат, при загрузке нужен тот же комплект планов. Загрузка заменяет текущую запись данного сочетания параметров. Данные не отправляются на сервер, после перезагрузки нужна сохранённая копия. SVG с четырьмя видами в масштабе 1:100 на листе 420 × 297 мм, печатать без автоподгонки. В сравнении ориентироваться на общий вид, не использовать для строительства.

### Перенос окружения F16 и F18

[проверено] На этом хосте Python 3.12.3, PyMuPDF 2.3, opencv-python-headless 5.0.0.93, IfcOpenShell 0.9.0.post1, Shapely 2.2.0, NumPy 2.5.5 в путях геометрии и 2.5.2 в базовой среде. Каталоги libs и worklibs в ранних командах — локальная установка библиотек. Для F16 и F18 можно использовать один интерпретатор с этими библиотеками и корнем проекта в PYTHONPATH. При установке в отдельную среду команды ниже заменяют привязку к соседнему дереву. [не проверено] Доступность всех версий на других платформах.

```bash
python3.12 -m venv tmp/hybrid/fresh/venv
source tmp/hybrid/fresh/venv/bin/activate
export PYTHONPATH=.
python -m pip install PyMuPDF==2.3 opencv-python-headless==5.0.0.93 ifcopenshell==0.9.0.post1 shapely==2.2.0 numpy==2.5.5 pytest
```

### F18 · стена с фрамугами

Для локального технического разбора только три файла из [описи](opening-supplement.tsv) в tmp/hybrid/fresh/od/page2, проверка SHA-256 перед чтением. Не переносить в viewer. [проверено] Вторая сборка совпала побайтно по четырём JSON. Первые две команды расчёта используют ручное соответствие проёмов. storefront_match из исходных PDF берёт только августовский лист, storefront_scores использует wall.json для оценки.

```bash
set -e
python - <<'PY'
import csv, subprocess
from pathlib import Path
dest = Path("tmp/hybrid/fresh/od/page2")
dest.mkdir(parents=True, exist_ok=True)
with open("docs/hybrid/opening-supplement.tsv") as f:
    for row in csv.DictReader(f, delimiter="\t"):
        path = dest / row["local"]
        if path.name in ("aug.pdf", "oct.pdf", "s.ifc") and not path.exists():
            subprocess.run(["curl", "-fLsS", row["source"], "-o", str(path)], check=True)
PY
dest=tmp/hybrid/fresh/od/page2
for module in storefront storefront_pdf storefront_match storefront_scores storefront_posts storefront_repeat; do
    python -m "tools.hybrid.fresh.$module"
done
cmp "$dest/storefront.json" docs/hybrid/storefront.json
cmp "$dest/storefront-match.json" docs/hybrid/storefront-match.json
cmp "$dest/posts.json" docs/hybrid/storefront-posts.json
cmp "$dest/repeats.json" docs/hybrid/storefront-repeat.json
python -m pytest -c /dev/null --noconftest -q tests/test_fresh_storefront.py
```

[проверено] Для F18 повторил установку в отдельную venv на этом хосте, pip check ошибок не нашёл, все четыре JSON совпали. В этом окружении 21 тест F16 и F18 проходит в изоляции. В общий tests/conftest.py входят зависимости основного продукта, включая pydantic, которые отсутствуют в минимальном окружении геометрии. В основном окружении тесты проверяются также с общим conftest.

### F19–20 · повтор из локальных первичных файлов

[проверено] Для полного повтора нужен исходный кэш согласно полям originals и packages (подготовка пакетов описана в F27) в [reproduce.toml](../../tools/hybrid/fresh/reproduce.toml). В корне tmp/hybrid/fresh файл housing.html — сохранённая [страница NDSU](https://www.ag.ndsu.edu/high-tunnel/extension-abe/buildingplans/housing), в ifc/ два IFC из [Field-Viewer](field-viewer.tsv). Остальные документы описаны выше и в [протоколе](new-data.md). Права и назначение сохраняются у каждого источника. Повтор ничего не скачивает. Нужны основное окружение с PyTorch и Node в PATH, а также venv из раздела F16 в указанном месте. Из корня дерева в основном окружении выполнить

```bash
export PYTHONPATH=.
tmp/hybrid/fresh/venv/bin/python -m pip install Pillow==12.3.0 ezdxf==1.4.5
python -m tools.hybrid.fresh.reproduce
```

Первая строка вывода — новый каталог repeat-*. В нём logs/ содержит индикаторы завершения *.ok и stderr каждого вызова. В check.json сравнить mismatch с пустым списком, changed с пустыми списками по всем каталогам. Программа также проверяет это кодом возврата. Входы — первичные файлы, шесть доверенных реестров в F24d, исследовательский код и настройки. Ожидаемые хеши снимаются отдельно из отчётов в docs/hybrid и [дополнительных сумм](replay-fixtures.json). Сверка байтов чувствительна к версии среды. Контрольные суммы RECORD описывают установочный манифест пакета. Никакой гарантии сетевой изоляции процесса это не даёт. Тексты, достоверность ручных измерений, опросы и правильность интерфейса требуют собственных проверок.

Для пересборки только паспортов на уже рассчитанных случаях F3, F5 и колоде F8

```bash
python -m tools.hybrid.fresh.passport
python -m pytest -q tests/test_fresh_{passport,reproduce}.py
node --test tests/screening.test.mjs
```

Сводку ответов F8 строить из того же каталога с четырьмя паспортами tmp/hybrid/fresh/passports/*.json и колодой в viewer. Команда `node tools/hybrid/fresh/panel_report.mjs первый.json второй.json` принимает выгруженные сеансы и сверяет связь с [реестром](passports.json). Изменение любого из четырёх паспортов требует заново проверить версию. Реальных ответов людей в репозитории нет.

### F22 · группировка через отделку

Из основного окружения. Зависимостей от исходных чертежей нет. Эта проверка добавлена отдельно после заморозки повтора F19.

```bash
export PYTHONPATH=.
mkdir -p tmp/hybrid/fresh/viewer
python -m tools.hybrid.fresh.grouping
cmp docs/hybrid/grouping.json tmp/hybrid/fresh/viewer/grouping.json
cp tools/hybrid/fresh/grouping.{html,mjs,css} tmp/hybrid/fresh/viewer/
python -m pytest -q tests/test_fresh_grouping.py
```

[проверено] В просмотрщике открыть grouping.html. Тест в DevBrowser при работающей раздаче на 18784 использует tests/grouping.browser.js, размер окна 390 и 1390 пикселей. Для каждой комбинации проверяются начало, конец и середина каждого диапазона с отделкой и без неё. Индексы в файле данных начинаются с нуля, на рисунке с единицы.

### F23 · точное число правок

Из основного окружения, после подготовки случаев F3, F5 и модулей F17. Можно выполнить в scratch-каталоге F19 с добавленными ниже модулями. Эталон читается специально для расчёта наилучшего пути. Никаких изменений входов генератора.

```bash
export PYTHONPATH=.
python -m tools.hybrid.fresh.edit_budget
python -m tools.hybrid.fresh.edit_slopes
node tools/hybrid/fresh/edit_replay.mjs
python -m pytest -q tests/test_fresh_edits.py
```

[проверено] В [результате](edit-replay.json) есть хеши всех цепочек в tmp/hybrid/fresh/edits. В [таблице](edits-plans.tsv) depth 1 разрешает только одно окно, 2 добавляет ряд, 3 этаж, 4 дом. Суффикс omit оставляет спорный проём в геометрии, но исключает из подсчёта. h0–h3 — максимум совпадений при бюджете до 0–3 правок. best — максимум при любом числе правок, edits — минимум команд до best. При недостижимой цели сравнивать best с n. [Проекция](edits-projected.tsv) меняет разрешение подрезки, [искусственная серия](edits-twins.tsv) воспроизводит схемы F6, режим без подрезки.

### F23c · как увидеть цепочки

[проверено] После F17 и F23 в корне дерева выполнить

```bash
node tools/hybrid/fresh/edit_demo.mjs
cp tools/hybrid/fresh/{steps.mjs,edit_steps.mjs,steps.html,grouping.css,workshop.html} tmp/hybrid/fresh/viewer/
node --test tests/edit_demo.test.mjs
```

Просмотр через steps.html. В DevBrowser сценарий tests/steps.browser.js рассчитан на раздачу по порту 18784 и временные вкладки. Измеряет варианты с разным бюджетом правок и выполняет технический импорт в мастерскую. Контрольная сумма цепочек проверяется при сборке, входов — также в браузере.

### F24 · Ramiráns

[проверено] Исходник 6118.pdf из [реестра](csic.tsv), только рисунок 10. Из корня дерева в среде F19, с pdfimages из Poppler. Для браузера нужна библиотека Three.js из F17.

```bash
D=tmp/hybrid/fresh
"$D/venv/bin/python" -m tools.hybrid.fresh.ramirans
pdfimages -j -f 8 -l 8 "$D/csic/6118.pdf" "$D/csic/source"
cp tools/hybrid/fresh/{index.html,module.html,module_scene.mjs,module_grid.mjs,module_ui.mjs,grouping.css} docs/hybrid/ramirans.json "$D/viewer/"; cp "$D/csic/source-000.jpg" "$D/viewer/ramirans.jpg"
python -m pytest -q tests/test_fresh_module.py
node --test tests/module_grid.test.mjs
```

Открыть module.html. При несовпадении SHA-256 рисунка с извлечением PyMuPDF разбор прервётся. В DevBrowser tests/module.browser.js проверяет варианты масштаба, разметку и выбор, в том числе по щелчку в 3D.

### F25 · перенос замеров одного типа

[проверено] Поверх F9, F10 и opening-given.json из F15. Сохранены [проекты, лицензии и первичные файлы](opening-design.tsv) OpeningDesign and the complete project team, CC BY-SA 4.0. Добавлены анонимизация идентификаторов типов, пересчёт высот и анализ пар. Выполнять отдельно после F24d в корне рабочего дерева.

```bash
export PYTHONPATH=.
set -e
tmp/hybrid/fresh/venv/bin/python -m tools.hybrid.fresh.od_types
python -m tools.hybrid.fresh.type_scores
python -m tools.hybrid.fresh.type_pairs
python -m tools.hybrid.fresh.type_datum
python -m pytest -q tests/test_fresh_types.py
```

[Таблица](opening-types.tsv) задаёт размер выборки n, обособленные замеры forced входят в queries. Знаменатель rate равен transferred. low, high, expected и random в единицах успешно перенесённых замеров. Метрика height оценивает разность высот, both требует допуска по обоим краям. [Пары](opening-type-pairs.json) даны без дублирования направлений. [Начала отсчёта](opening-type-datum.json) используют индексы полостей от нуля из файла levels.json соответствующего проекта. Нулевое число пар не даёт оценки точности.

### F26 · обмер и GLB

[проверено] Нужны данные мастерской F17 и модули браузера в viewer/, включая three.module.js и three-license.txt версии r160. Используется Node 22.23.3. Файл house3.pdf из F5, Tasmanian Cottage, Jiri Lev, architect. Паспорт ручного ввода лежит в tools/hybrid/fresh/cottage-trace.json. Зависимости доступны через публичный npm. Сначала подготовка, из корня дерева.

```bash
export PYTHONPATH=.
D=tmp/hybrid/fresh
mkdir -p "$D/export"
(cd "$D/export" && npm pack three@0.160.0 --ignore-scripts && npm pack gltf-validator@2.0.0-dev.3.10 --ignore-scripts)
(cd "$D/export" && npm install gltf-validator@2.0.0-dev.3.10 --prefix . --save-exact --no-fund --no-audit --ignore-scripts)
python -m tools.hybrid.fresh.glb_assets
tmp/hybrid/fresh/venv/bin/python - <<'PY'
from tools.hybrid.fresh.lev import DIR, SHA
from hashlib import sha256
import pymupdf
source=DIR/'house3.pdf'
assert sha256(source.read_bytes()).hexdigest()==SHA[3]
with pymupdf.open(source) as d:
 page=d[2]
 print(page.rect, page.get_text()[:60])
 pix=page.get_pixmap(matrix=pymupdf.Matrix(2.5,2.5),clip=pymupdf.Rect(360,204,814,560))
 out=DIR/'trace.png'
 pix.save(out)
 print(out,pix.width,pix.height,sha256(out.read_bytes()).hexdigest())
PY
D=tmp/hybrid/fresh; cp tools/hybrid/fresh/{glb.mjs,workshop_scene.mjs,trace.html,trace.mjs,trace.css,trace_ui.mjs,cottage-trace.json,workshop.html,workshop_ui.mjs,index.html} "$D/viewer"; cp "$D/lev/trace.png" "$D/viewer"
node --test tests/trace.test.mjs
node tools/hybrid/fresh/trace_audit.mjs
node tools/hybrid/fresh/glb_check.mjs
cp "$D/export/files/trace-given.glb" "$D/viewer/cottage.glb"
```

[проверено] [Сверка с размерами](trace-check.json). Поля axis и width в items заданы в миллиметрах, знак соответствует разности обмера и цепочки. В baseline поле edge означает худшую по модулю из двух кромок каждого проёма. [Результаты GLB](glb-check.json). Выгрузка GLB создаёт отдельные части модели, включая основание. При вычислении max_um проверяются стены с заполнениями, отделка и скаты до поворота сцены. Поворот корневого узла проверен отдельно. В DevBrowser при раздаче каталога viewer/ на порту 18784 сначала tests/trace.browser.js, затем tests/glb.browser.js. Второй сценарий сравнивает байты Cottage из Node и Chromium, открывает выгрузку и показывает результат.

### F27 · от первичных файлов до галереи

Для запуска по разделу F19–20 дополнительно нужны два архива npm. В окружении с Node и npm выполнить по одному разу, если архивов в кэше ещё нет.

```bash
D=tmp/hybrid/fresh
mkdir -p "$D/export"
(cd "$D/export" && npm pack three@0.160.0 --ignore-scripts && npm pack gltf-validator@2.0.0-dev.3.10 --ignore-scripts)
```

[проверено] Сборщик сверяет SHA-256 обоих архивов до чтения элементов. Явная установка npm install для этого пути не требуется. Порядок запуска из корня с теми же двумя окружениями, что в F19–20

```bash
set -eo pipefail
export PYTHONPATH=.
D=tmp/hybrid/fresh
log=$(mktemp "$D/repeat-log-XXXXXX")
python -m tools.hybrid.fresh.reproduce | tee "$log"
result=$(head -1 "$log")
python -m http.server 18784 --bind 127.0.0.1 --directory "$result/$D/viewer"
```

Открыть /study.html. При уже работающей раздаче выбрать свободный порт. [Манифест](gallery-check.json) фиксирует все 97 файлов каталога viewer, включая статические модули, планы, образец GLB и иллюстрации. [Конфигурация](../../tools/hybrid/fresh/reproduce.toml) и [проверки](../../tests/test_fresh_reproduce.py) относятся к повтору новых наблюдений. Подлинность источников и визуальная оценка не устанавливаются равенством байтов. В демонстрации содержатся примеры с ответами. Для независимого просмотра давать только соответствующее задание. В условиях пилота независимость сеансов требует отдельного контроля.

### F28 · отдельная сверка описи

Для агрегирования [таблицы](candidate-ledger.tsv) из корня достаточно основной среды и репозитория. Сверку 55 локальных файлов запускать отдельно, если полный кэш просмотра доступен. Опись в функции documents() модуля candidates содержит точные пути в tmp/hybrid/fresh. Файлы HABS, Puuinfo, Studiolada и исторические PDF CSIC в зрительской части не требуются.

```bash
export PYTHONPATH=.
python -m pytest -q tests/test_fresh_candidates.py
python - <<'PY'
import json
from tools.hybrid.fresh import candidates as c
assert c.audit(c.read('candidate-ledger')) == json.loads((c.DOC/'candidate-counts.json').read_text())
PY
# Дополнительно при полном кэше
python -m tools.hybrid.fresh.candidates
```

### F29 · два проекта по ведомостям

[проверено] Отдельно после F27. Нужны данные F5, паспорта F20, зависимости из npm и проверенная галерея F27. Из каталога со всеми этими выходами и кодом F29

```bash
export PYTHONPATH=.
D=tmp/hybrid/fresh
tmp/hybrid/fresh/venv/bin/python -m tools.hybrid.fresh.measured
node tools/hybrid/fresh/measured_export.mjs
python -m tools.hybrid.fresh.measured_check
python -m pytest -q tests/test_fresh_measured.py
node --test tests/measured.test.mjs
cp "$D"/viewer/{GLTFLoader.js,BufferGeometryUtils.js,three.module.js,three-license.txt,cottage.glb} "$D/measured/"
cp tools/hybrid/fresh/{measured_ui.mjs,measured.css} "$D/measured/"
cp tools/hybrid/fresh/measured.html "$D/measured/index.html"
tmp/hybrid/fresh/venv/bin/python -m tools.hybrid.fresh.facade_check
cp tools/hybrid/fresh/contours.mjs docs/hybrid/facade-check.json "$D/measured/"
python -m http.server 18785 --bind 127.0.0.1 --directory "$D/measured"
```

[проверено] Только для локального просмотра. В F29 до добавления F30 в measured/ 10 файлов, включая три GLB. lev2.glb и lev3.glb — интерпретации по ведомостям Jiri Lev, architect, cottage.glb — эскиз с предложенными высотами из F26. В браузере открыть / или /#lev2. Сценарий tests/measured.browser.js запускается в DevBrowser на указанном порту. Сверка GLB в Python специализирована для этих версий. Поля max_edge_um и wall_delta_mm2 в [отчёте](measured-check.json) даны по маркам и сторонам соответственно.

### F30 · отклонения от линий фасадов

После сборки F29 нужны те же оригиналы двух PDF. Повторить из корня дерева до запуска просмотра на 18785

```bash
export PYTHONPATH=.
D=tmp/hybrid/fresh
tmp/hybrid/fresh/venv/bin/python -m tools.hybrid.fresh.facade_check
python -m pytest -q tests/test_fresh_facades.py
cp tools/hybrid/fresh/contours.mjs docs/hybrid/facade-check.json "$D/measured/"
```

[проверено] В итоговой раздаче 12 файлов. При переходе к /#comparison доступны оба контура из PDF, прямоугольник из GLB и вариант с условными высотами. Метрики и соглашения описаны в [F30](new-data.md#f30--контроль-по-другому-листу). В каждом виде [отчёта](facade-check.json) для штрихов указаны bounds_pt с началом в левом верхнем углу листа, lines в мм от левого края стены и пола. В edges записаны отклонения линии от блока слева, снизу, справа и сверху. Округление до четырёх десятичных знаков после расчёта. В summary значения width_delta_max_mm показывают максимальное абсолютное отклонение разницы наружной ширины и блока от 140 мм у окон.

### F31 · продолжить проверенный повтор F27

[проверено] Для основного прогона см. F19–20 и F27. Первый выведенный путь указывает на каталог с check.json. Если лог сохранён в tmp/hybrid/fresh/complete.log, выполнить из корня дерева в основном окружении

```bash
export PYTHONPATH=.
D=tmp/hybrid/fresh
base=$(head -1 "$D/complete.log")
python -m tools.hybrid.fresh.supplement "$base"
python -m pytest -q tests/test_fresh_{reproduce,supplement}.py
```

[проверено] [Дополнение](../../tools/hybrid/fresh/supplement.py) использует ветвь supplement в [общем списке](../../tools/hybrid/fresh/reproduce.toml). До запуска проверяются все 104 результата сохранённой сборки F27 по отчёту и фактическим файлам. Требуется кэш всех 55 документов F28 из [описи](candidate-ledger.tsv), включая источники только для просмотра, и пакет gltf-validator из F27. Входы описаны в [протоколе повтора](replay-supplement.json). В отдельный пустой каталог переносятся 11 проверенных файлов из F27. Помимо них копируются текущие скрипты, реестры и первичные файлы. Все четыре результата F28–30 формируются заново, сравниваются с версиями в docs/hybrid и сохраняются в новом каталоге с собственным check.json. Обучение и извлечение из IFC не повторяются на этом шаге.

[проверено] Для обновления локального каталога measured/ после отдельных шагов F29–30 вместо ручных копирований запустить `python -m tools.hybrid.fresh.measured_gallery`. Требуются две собранные модели в measured/, готовый viewer/ и facade-check.json. Сверить [состав каталога](measured-gallery.json). Другие файлы, ссылки и вложенные папки запрещены. Серверу указывать только каталог просмотра, без его родителей.

### F32 · карточка до обмера

```bash
export PYTHONPATH=.
python -m tools.hybrid.fresh.intake_page
node --test tests/{screening,intake}.test.mjs
```

[проверено] Готовый файл tmp/hybrid/fresh/intake/index.html открывается прямо с диска в Chromium. Для браузерного сценария tests/intake.browser.js запустить `python -m http.server 18786 --bind 127.0.0.1 --directory tmp/hybrid/fresh/intake`. Проверен также вариант сценария с адресом локального файла. Памятка составителю в [порядке просмотра](quality.md#новый-комплект-до-обмера--f32).

### F33 · автономные страницы

После F31 выполнить в корне дерева `PYTHONPATH=. python -m tools.hybrid.fresh.portable`. [Сборщик](../../tools/hybrid/fresh/portable.py) сверяет 12 файлов по описи F31. Результат в tmp/hybrid/fresh/portable, отдельно [два хеша](portable.json). Для просмотра открыть models.html в современном браузере с WebGL 2 и поддержкой карт импорта модулей. Для экспертизы нового проекта достаточно intake.html. Не давать рецензентам примеры с ответами до заполнения карточек.

[проверено] `python -m pytest -q tests/test_fresh_portable.py`. Сценарий tests/portable.browser.js запускает локальный файл в Chromium на хосте этого дерева. Для переноса изменить путь file в сценарии. Лицензия MIT Three.js включена в HTML. Ссылки на сайт архитектора открываются только по выбору пользователя и требуют подключения.

### F34 · проекции из GLB для печати

[проверено] После F29–31, в корне дерева с основной средой Python, defusedxml 0.7.1, rsvg-convert 2.58.0, Cairo 1.18.0 и DejaVu Sans выполнить

```bash
export PYTHONPATH=.
sh tools/hybrid/fresh/proof.sh
python -m pytest -q tests/test_fresh_proof.py
```

[Сборщик](../../tools/hybrid/fresh/proof.py) проверяет входы F31, выводит lev2.svg и lev3.svg в tmp/hybrid/fresh/sheets. Сценарий собирает из них facades.pdf. [Проверка](../../tools/hybrid/fresh/proof_check.py) через PyMuPDF в среде геометрии заново считывает векторные линии и сверяет с паспортами. В [отчёте](proof.json) максимальное отклонение дано в миллиметрах на странице. Оно зависит от преобразования координат при записи. Для печати нужен A3, 100 процентов, отключить подгонку. Отрезок 5 м должен занять 50 мм. При других шрифтах и версиях библиотек PDF может отличаться побайтно.
