# Studio и Lab на Orange

Продакшен обслуживает https://facade.indes-orange.ru/ и /lab. Caddy из
indes-orangepi/orangepi-infra проверяет пароль, убирает Authorization и передаёт
запрос на 127.0.0.1:18015. Docker запускает приложение после перезагрузки VPS.
Каталог /opt/genfacade/outputs хранит проекты вне контейнера. Его нужно
резервировать отдельно от кода.

## Выпуск

После слияния в main запускается studio.yml. Можно повторить через Run workflow
на main. На VPS genfacade-release.timer каждые три минуты ищет последний успешный
запуск и сверяет SHA с текущей вершиной main. В GitHub нет ключа администратора
VPS. Проверка Actions подтверждает возможность выпуска. Установленный SHA
показывает команда ниже на Orange.

```sh
cat /opt/genfacade/live
systemctl list-timers genfacade-release.timer
journalctl -u genfacade-release.service -n 25
docker logs --tail 20 genfacade-web
```

Установщик проверяет новую сборку на 18016 до остановки рабочей. После замены
повторяет проверки на 18015 и проверяет 401 на обоих публичных адресах.
При ошибке возвращает предыдущий контейнер. Между остановкой старого и стартом
нового возможна пауза. Для отмены уже успешного выпуска вернуть изменения в main
через PR. Для проверки логики отката локально выполнить
`bash deploy/studio/test-release.sh`.

На новом VPS после настройки Caddy и Docker выполнить от root из проверенной
копии репозитория. При изменениях установщика, системных файлов и базового
образа обновить их отдельно. Сервис скачивает только исходники приложения.

```sh
install -d /opt/genfacade
install -d -o 10001 -g 10001 /opt/genfacade/outputs
install -m 755 deploy/studio/release.sh /opt/genfacade/
install -m 644 deploy/studio/genfacade-release.* /etc/systemd/system/
docker build -t genfacade-studio:cpu deploy/studio
systemctl daemon-reload
systemctl enable --now genfacade-release.timer
```

## Вычисления

GPU запускается отдельно через gpu.yml с main на подготовленном home-3060.
Сначала проверить очередь. Для гибридного редактора выбрать studio_serve
с edit_run=49428879591, для принятой модели после экзамена studio_native_serve
с номером полного обучения. Ветка 648-edit-dialog содержит прежний сервер
и используется для эксперимента. Для вычислителя workflow берёт ревизию
750d81df0a3d020b1ae444896bced0d5fb4fc241 и добавляет только API и схему обмена.
При изменении контракта обновить номер протокола с обеих сторон.

Вычислитель подключается обратным туннелем на 127.0.0.1:18014. На VPS
`curl -fsS http://127.0.0.1:18014/status` показывает модель и режим.
Сессия завершается при отмене задания или через 72 часа. Для возобновления
повторить запуск с тем же адаптером. Без GPU открываются оба приложения
и сохранённые версии. На запрос к моделям сервер возвращает 503.

## Снимок для Lab

До первого выпуска подготовить снимок на машине с корпусами и выгруженными
отчётами. Текущий набор включает данные шагов 1 и 4, размеченные дома,
фотографии, оценки по референсам и кривые обучения. Полные исходные архивы
и адаптеры в него не входят. Содержимое не публиковать в git и артефактах PR.

```sh
set -eo pipefail
stamp=$(date -u +%Y%m%d-%H%M%S)
ssh "$ORANGE" "install -d -m700 /opt/genfacade/lab && mkdir /opt/genfacade/lab/$stamp"
bash deploy/studio/export-lab.sh | ssh "$ORANGE" "cd /opt/genfacade/lab/$stamp && tar --no-same-owner -xzf -"
ssh "$ORANGE" "cd /opt/genfacade/lab && bash -s -- $stamp && ln -s $stamp next && mv -Tf next current" <deploy/studio/prepare-lab.sh
```

Контейнер подключает data и tmp снимка только для чтения при следующем
выпуске. Подготовка нового снимка не меняет уже работающий контейнер.
Таблицы docs/metrics-results.md поступают из main вместе с кодом. Проверка
требует все четыре источника, полный корпус вместо 40 демонстрационных
примеров, отчёты, кривые, таблицы документации и каталог.

При наличии в снимок входят планы из `data/resplan/houses` и файлы просмотра
из `data/metrics` (JSON, SVG, PNG). Внутри `metrics` каталог `final` содержит
Test64 (`blind`, `with_openings`, `reports`, `scores`), `blender` содержит
`blender`, `gpt` и `comparison.json`, `photo` содержит PNG. Lab также ищет
эти три каталога в `outputs/metrics`. Приоритет у переменных окружения
`GENFACADE_METRICS_FINAL_DIR`, `GENFACADE_METRICS_BLENDER_DIR` и
`GENFACADE_METRICS_PHOTO_DIR`. Для экспорта положите листы в
`data/metrics/e2e/<id>/06_sheet.json` (например, `e2e-01`). Проверка архива
из 17 домов — `tar -tzf lab.tar.gz | grep -c '^data/metrics/e2e/e2e-[0-9][0-9]/06_sheet.json$'`.

В Датасетах и Метриках Lab ищет каждый лист сначала в `GENFACADE_METRICS_E2E_DIR`,
затем в `data/metrics/e2e`, `outputs/metrics/e2e` и `outputs/e2e-pilot*`.
В каталоге дома поддерживаются оба имени, `06_sheet.json` и исходное `sheet.json`.
Без листа доступны план и таблица. Лист повторного прогона не меняет статистику пилота.

Для раздела «GPT и LLM» перед экспортом выполните
`python3 -m tools.export_frontier_lab outputs/frontier/exp-a-751 data/metrics/final`.
В `data/metrics/frontier` должны быть только три файла снимка для браузера
(`frontier.json`, `frontier.bin`, `requests.bin`). Каталог подключается при старте.
Исходные журналы SQLite остаются на машине эксперимента.
