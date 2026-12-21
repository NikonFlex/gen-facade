"""Локальная сборка отдельным процессом Node. Изменения живут в браузере."""

import json
import subprocess
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import BoundedSemaphore
from urllib.parse import parse_qs, urlsplit

from tools.hybrid.fresh.format33 import wire
from tools.hybrid.fresh.world33 import audit, description

GROUPS = {
    "gallery": "Галерея 3.1",
    "matrix": "Ландшафты",
    "context29": "Контекст 2.9",
    "support": "Опоры и сток",
    "catalog": "Примеры параметров",
    "extra": "Дополнительные настройки",
    "functional28": "Функции дома",
    "samples30": "Объёмы и крыши",
    "decor": "Детали",
}


def help_page(meta):
    def table(labels, rows):
        def row(tag, values):
            return "<tr>" + "".join(f"<{tag}>{escape(str(v))}</{tag}>" for v in values) + "</tr>"

        return (
            "<table><thead>"
            + row("th", labels)
            + "</thead><tbody>"
            + "".join(row("td", r) for r in rows)
            + "</tbody></table>"
        )

    fields = table(
        ["Раздел", "Ключ", "Значение", "По умолчанию"],
        (
            (g, k, n, wire.json_text(meta["defaults"][k]) if k in meta["defaults"] else "—")
            for g, k, n in description.FIELDS
        ),
    )
    codes = table(
        ["Код", "Группа", "Название"], ((i, g, label) for i, g, _, label in meta["catalog"])
    )
    return f"""<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Справочник проекта · GenFacade</title>
<style>body{{margin:32px auto;padding:0 4%;max-width:980px;background:#f7f6f1;color:#193134;
font:16px/1.5 system-ui}} h2{{margin:2em 0 .4em}} table{{width:100%;border-collapse:collapse;
background:white}}div{{overflow:auto}}td,th{{text-align:left;padding:.6em;
border-bottom:1px solid #ddd}}
a,code{{color:#096450}}tr:hover{{background:#e8f4ec}}
th{{background:#dcece4}}</style>
<a href="../">← К редактору</a><h1>Поля дома и окружения</h1>
<a href="#yard">Участок и камера</a> · <a href="#house">Дом</a> · <a href="#decor">Детали</a>
<p>G1 хранит проект студии 2.5. I1 хранит только вход генератора. Отчёт о сборке
содержит расчёты и фактическую геометрию. Изменяйте вход, чтобы пересчитать результат.</p>
<h2 id="yard">Участок и камера</h2>
<p>Координаты дома — X вправо, Y в глубину. В плане сада Z = −Y.
Границы соседей <code>location.neighbours[].bounds</code> — [x₁, y₁, x₂, y₂] в метрах.
<code>top</code> отсчитывается от пола первого этажа. Объёмы должны быть за границей участка.
<code>location.plot</code> задаёт расчётный прямоугольник и улицы, <code>garden.plot</code>
выбирает контур сада. Согласуйте азимут входа <code>front</code> в обеих записях.</p>
<p><code>garden.terrain</code> — ровно, подъём или спуск. В G1 это grade 0, 1 или −1.
При ненулевом уклоне location.grade или отдельном подходе location.site сад не строится.
<code>garden.place</code> — номер площадки с единицы (в проекте row с нуля). Уберите поле
для подбора по priority — base, street, path, sun или view. День day — 80, 172 или 355.
Доля солнца относится к лучам площадки за выбранный день.</p>
<p>house — идентификатор карточки, garden — строка с кодом сада либо auto.
view — front, top или back. Камера в разделе view задаётся тремя числами
[поворот в радианах, подъём в радианах, масштаб]. focus включает приближение к дому.</p>
<h3>Контур · garden.plot</h3>{table(["Номер", "Контур"], enumerate(meta["plots"]))}
<h3>Сад · garden.garden</h3>
{table(["Строка", "Оформление"], ((f'"{i}"', n) for i, n in enumerate(meta["gardens"])))}
<h2 id="house">Дом и расчёты</h2><p>Поля можно пропускать. Умолчания взяты из каталога студии.
Объекты и массивы редактируются по примерам. У каждого сочетания свои ограничения.</p>
<div>{fields}</div><h2 id="decor">Коды оформления</h2>
<p>Список <code>finish.decor.items</code> задаёт запрос. Применённые коды находятся в
<code>house.applied</code>, пропущенные в <code>house.skipped</code> отчёта. Основания по стенам
смотрите в <code>geometry.decor.log</code>.</p><div>{codes}</div></html>"""


def render(site, kind, data):
    forms = description.forms(kind, data)
    observed = audit.invoke(site, "single", {"kind": kind, "data": data})
    return {**forms, "project": data, "observed": observed}


class Handler(BaseHTTPRequestHandler):
    site = audit.SITE
    samples = {}
    files = {}
    jobs = BoundedSemaphore(3)

    def send(self, code, payload, mime="application/json"):
        if not isinstance(payload, bytes):
            payload = wire.json_text(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        uri = urlsplit(self.path)
        if uri.path in self.files:
            content, mime = self.files[uri.path]
            return self.send(200, content, mime)
        if uri.path == "/api/example":
            sample = self.samples.get(parse_qs(uri.query).get("id", [""])[0])
            if sample:
                return self.convert(sample["kind"], sample["data"])
        self.send(404, {"error": "Пример не найден"})

    def do_POST(self):
        if self.path != "/api/convert":
            return self.send(404, {})
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if not 0 < n <= wire.MAX_BYTES * 6 + 256:
                raise ValueError("Размер документа превышен")
            raw = json.loads(self.rfile.read(n), object_pairs_hook=description.unique)
            if not isinstance(raw, dict) or not isinstance(raw.get("text"), str):
                raise ValueError("Нужен текст проекта")
            kind, data = description.parse(raw.get("source"), raw["text"])
        except (ValueError, RecursionError, OverflowError) as exc:
            return self.send(400, {"error": str(exc)[:400]})
        self.convert(kind, data)

    def convert(self, kind, data):
        try:
            with self.jobs:
                result = render(self.site, kind, data)
            self.send(200, result)
        except subprocess.TimeoutExpired:
            self.send(400, {"error": "Истекло время расчёта. Упростите параметры."})
        except (ValueError, RecursionError, OverflowError) as exc:
            self.send(400, {"error": str(exc)[:400]})


def serve(site, port):
    meta = audit.library(site)
    Handler.site = site
    Handler.samples = {r["id"]: r for r in meta["rows"]}
    choices = [
        dict(id=r["id"], title=r["title"], group=GROUPS.get(r["group"], r["group"]))
        for r in meta["rows"]
    ]
    for name, mime in (
        ("index.html", "text/html"),
        ("style.css", "text/css"),
        ("ui.mjs", "text/javascript"),
    ):
        Handler.files["/" + name] = ((description.HERE / name).read_bytes(), mime)
    Handler.files["/"] = Handler.files["/index.html"]
    Handler.files["/studio/"] = ((site / "index.html").read_bytes(), "text/html")
    Handler.files["/fields/"] = (help_page(meta).encode(), "text/html")
    Handler.files["/api/examples"] = (wire.json_text(choices).encode(), "application/json")
    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        server.serve_forever()
