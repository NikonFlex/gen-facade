"""Локальная демонстрация. Редактируемые данные не пишутся в файлы."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import ValidationError

from tools.hybrid.fresh.format33 import cases, codec, measure, wire


def convert(payload, kinds, count):
    if not isinstance(payload, dict) or not all(
        isinstance(payload.get(k), str) for k in ("id", "source", "text")
    ):
        raise ValueError("Нужны строки id, source, text")
    kind = kinds.get(payload["id"])
    loaders = {"yaml": codec.read_yaml, "compact": codec.parse}
    source = payload["source"]
    if not kind or source not in loaders:
        raise ValueError("Проверьте пример и направление перевода")
    data = loaders[source](kind, payload["text"])
    forms = measure.representations(kind, data)
    result = {k: forms[k] for k in ("compact", "yaml")}
    result["tokens"] = {k: count(forms[k]) for k in ("compact", "yaml", "json")}
    return result


def examples(pilot, gallery):
    reply = measure.pilot_data(pilot)["rect-033000"]
    manual = cases.examples()
    return [
        (
            "start",
            "Параметры · дом 33000",
            "P1",
            measure.patch(reply),
            "Три позиции задают этажность, крышу и стиль. Попробуйте поменять этажность на 2.",
        ),
        (
            "edit",
            "Правка · водостоки и трубы",
            "N1",
            measure.patch(manual["clear"]),
            "В правке указывают только изменяемые поля. Ноль и false явно отключают свойства.",
        ),
        (
            "porch",
            "Правка · крытая терраса",
            "N1",
            measure.patch(manual["porch"]),
            "Параметры террасы передаются вложенным объектом.",
        ),
        (
            "answer",
            "Ответ · операции со стенами",
            "R1",
            manual["walls"],
            "Полный ответ шага 1 с репликой и двумя операциями. Порядок операций важен.",
        ),
        (
            "spec",
            "Дом 33000 · HouseSpec",
            "H1",
            measure.house(pilot, "rect-033000"),
            "Параметры проекта без полей по умолчанию. Геометрия плана хранится отдельно.",
        ),
        (
            "studio",
            "Прованс · проект галереи 3.1",
            "G1",
            measure.gallery(gallery)["a22-4"],
            "Исходный проект студии 2.5. Проверяется структура документа, без пересборки сцены.",
        ),
    ]


def _error(ex):
    if isinstance(ex, ValidationError):
        err = ex.errors(include_input=False, include_url=False)[0]
        field = ".".join(map(str, err["loc"]))
        return f"Проверьте поле {field}. {err['msg']}"
    return str(ex)[:320]


class Editor(BaseHTTPRequestHandler):
    samples: bytes
    kinds: dict
    count: staticmethod

    def send(self, status, data, mime="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/":
            self.send(200, Path(__file__).with_name("index.html").read_bytes(), "text/html")
        elif path == "/api/examples":
            self.send(200, self.samples)
        elif path == "/favicon.ico":
            self.send(204, b"")
        else:
            self.send(404, b"{}")

    def do_POST(self):
        if self.path != "/api/convert":
            self.send(404, b"{}")
            return
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if not 0 < n <= 6 * wire.MAX_BYTES + 256:
                raise ValueError("Превышен размер запроса")
            raw = json.loads(self.rfile.read(n))
            result = convert(raw, self.kinds, self.count)
            self.send(200, wire.json_text(result).encode())
        except (ValueError, RecursionError, OverflowError) as ex:
            self.send(400, json.dumps({"error": _error(ex)}).encode())


def serve(port, inputs, count):
    Editor.kinds = {key: kind for key, _, kind, _, _ in inputs}
    Editor.count = staticmethod(count)
    data = []
    for key, title, kind, obj, note in inputs:
        payload = {"id": key, "source": "yaml", "text": codec.render_yaml(kind, obj)}
        result = convert(payload, Editor.kinds, count)
        data.append({"id": key, "title": title, "note": note, **result})
    Editor.samples = wire.json_text(data).encode()
    with ThreadingHTTPServer(("127.0.0.1", port), Editor) as httpd:
        httpd.serve_forever()
