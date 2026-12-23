# gf#861 · Контракт пилота v1

Один неизменяемый house = {id,outline,project,plan,doors}. project — snapshot25 {version,input,yard,camera,focus}, input.fixed=null, rooms=plan.zones. doors — массив по стенам с дверями каталога, с пустыми строками для стен без дверей. Контур, этажность, привязки дверей, план, соседи и участок неизменны.

Вход compile(lib,house,program) в tools/hybrid/gf861/engine/index.mjs синхронный. Одна программа для примера

~~~json
{"style":{"id":5,"variant":null},"profile":"wide","theme":3,"colors":{},"material":"wood","secondary":"stone","finish":"base","bands":[],"roof":{"type":"gable","form":null},"deck":"terrace","decor":{"items":[37,45,98,109,110],"required":[37],"forbid":[5,6],"density":4,"families":{},"overrides":{}},"composition":"open","rhythm":"paired","order":"gable","ops":[{"room":"1-4","floor":1,"wall":0,"ordinal":0,"op":"split"}]}
~~~

Обязательны style, decor, finish, roof, composition, rhythm, ops. Остальные поля наследуют house.project.input. style.id 1…24, variant=null или label замещающего рецепта. style=null только для штатной программы с исходным декором. К рецепту добавляются items. decor поддерживает нативные настройки Студии. Для roof.type брать gable/hip/flat/shed, form=null/half/cross/compound, опционально rise, ridgeAt, fold. По умолчанию для hip вне bar — compound. Полосы по finishes.mjs. Окно определяется по комнате, этажу и стене, порядковый номер от нуля по u. Операторы split, remove, shift с dx=-0.4 либо 0.4 в метрах. Нет цели или несовместима геометрия — явный отказ. Никаких скрытых переборов. До двух generate на слот (исходная раскладка и итоговая материализация). catalogue → ops → levelled → checkGrid. Отдельно нативный B0 с флагом native:true, без levelled, со штатным каталогом. Цель сравнения именно с исходным генератором. Ветка B_rand использует тот же levelled, что обе версии агента.

Выход JSON {ok, calls, reason, diagnostics, project, lux, rays201, quality, applied, skipped, log, hash, svg, windows}. При отказе обязательны только ok:false, calls, reason (строка), diagnostics (массив объектов с code, direction). При успехе project — snapshot25 c финальным input.fixed для 3D, lux и rays201 — словари id комнаты → число, quality от measureFacade, applied и skipped — массивы числовых кодов, log — журнал decor, hash — sha256 SVG, svg — строка sheet, windows — плоский массив {room,floor,wall,u,width,b,t}. Паспорт хранит и другие поля по необходимости. Бриф оценивается отдельно на фактической геометрии.

Данные запуска в outputs/gf861. panel.json = {houses:[house,...], briefs:[{id,text},...]}. Брифы light, private, modern, classic. Методы b0, random, once, agent. Каждая строка raw/<house.id>.json содержит объект {id, tasks:[{brief,method,trials,portfolio,front},...]}. brief — строковый id. trials — 9 результатов {slot,program,result,score,full,checks,light,privacy,eligible}, slot от 1, score доля условий, full булево, checks словарь флагов, light минимум лк гостиных, privacy максимум по спальням. result без svg, но со всем project при успехе. portfolio и front — списки slot, первым в portfolio рекомендованный. summary.json — сводка. Галерея берёт panel.json и raw, восстанавливает SVG по project. Данные не отправляются в сеть.

Для проверки соседства успешный результат также содержит neighbourWindows из h.metrics.neighbours.windows. При дефиците уточнений B0 допускается 7–8 слотов с указанием причины.

## Пример вызова из корня

~~~js
import {compile} from './tools/hybrid/gf861/engine/index.mjs';
import {lib,read} from './tools/hybrid/gf88/scan.mjs';
import {grammar} from './tools/hybrid/gf861/grammar.mjs';
const house=read('outputs/gf861/panel.json').houses[0];
const program=grammar(house)[0].programs[0];
const result=compile(lib,house,program);
~~~

Коды реестра проверяются через catalog21 и нативные правила. Указание кода не гарантирует материализацию. Статус skip с причиной виден в log. required требует размещения, forbid запрещает. Для вырезов 21/30/35/175 действуют ограничения Студии при закреплённых окнах. Изменение состава дверей запрещено также при смене deck. Входы подбора угла и освещения отключены при компиляции. Конфигурация участка и сада хранится в проекте 2.5 для открытия полной сцены 3.7. Отдельно проверяем экранную геометрию и применённые коды исходных 48 домов.
