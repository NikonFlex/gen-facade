"""Лексика версии 1. Заголовок и проверка схемы — в codec.py."""

import json
import re

MAX_DEPTH = 24
MAX_BYTES = 65536
KEY = re.compile(r"[A-Za-z_][A-Za-z_0-9]*")
FIELD = re.compile(r"[A-Za-z_][A-Za-z_0-9]*|[0-9]+")
NUMBER = re.compile(r"-?(?:0|[1-9][0-9]*)(?:[.][0-9]+)?(?:[eE][+-]?[0-9]+)?")
CORE = ("floors", "roof_kind", "style")
LITERALS = {"true", "false", "null"}


def limit(text):
    if len(text.encode("utf-8")) > MAX_BYTES:
        raise ValueError("Документ превышает 64 КиБ")


def json_text(value):
    return json.dumps(
        value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
    )


def atom(value):
    if isinstance(value, str) and KEY.fullmatch(value) and value not in LITERALS:
        return value
    return json_text(value)


def value_text(value, depth):
    if depth > MAX_DEPTH:
        raise ValueError("Слишком глубокая вложенность")
    if isinstance(value, dict):
        return "{" + pairs(value, depth) + "}"
    if isinstance(value, list):
        return "[" + ",".join(value_text(x, depth + 1) for x in value) + "]"
    return atom(value)


def pairs(data, depth):
    entries = []
    for key in sorted(data):
        if not isinstance(key, str) or not key:
            raise ValueError(f"Недопустимый ключ {key!r}")
        name = key if FIELD.fullmatch(key) else json_text(key)
        entries.append(name + "=" + value_text(data[key], depth + 1))
    return " ".join(entries)


def write(kind, data):
    fields = dict(data)
    head = [kind]
    if kind == "P1":
        head.extend(atom(fields.pop(k)) if k in fields else "-" for k in CORE)
    if fields:
        head.append(pairs(fields, 0))
    return " ".join(head)


class Reader:
    def __init__(self, text):
        self.text = text.strip()
        self.pos = 0

    def error(self, expected):
        return ValueError(f"Позиция {self.pos + 1}. Ожидается {expected}")

    def take(self, token):
        if self.text.startswith(token, self.pos):
            self.pos += len(token)
            return True
        return False

    def space(self, mandatory=False):
        start = self.pos
        while self.pos < len(self.text) and self.text[self.pos].isspace():
            self.pos += 1
        if mandatory and self.pos == start:
            raise self.error("пробел")

    def scalar(self):
        if self.text.startswith('"', self.pos):
            s, self.pos = json.JSONDecoder().raw_decode(self.text, self.pos)
            return s
        m = KEY.match(self.text, self.pos) or NUMBER.match(self.text, self.pos)
        if not m:
            raise self.error("строка, число, true, false или null")
        word = m.group()
        self.pos = m.end()
        if m.re is KEY and word not in LITERALS:
            return word
        return json.loads(word)

    def value(self, depth):
        if depth > MAX_DEPTH:
            raise self.error("меньшая вложенность")
        if self.take("{"):
            return self.mapping({}, depth)
        if not self.take("["):
            return self.scalar()
        result = []
        self.space()
        if self.take("]"):
            return result
        while True:
            result.append(self.value(depth + 1))
            self.space()
            if self.take("]"):
                return result
            if not self.take(","):
                raise self.error("запятая или конец списка")
            self.space()

    def mapping(self, fields, depth):
        self.space()
        while self.pos < len(self.text):
            if depth and self.take("}"):
                return fields
            if self.text.startswith('"', self.pos):
                key = self.scalar()
                if not key:
                    raise self.error("непустое имя поля")
            else:
                m = FIELD.match(self.text, self.pos)
                if not m:
                    raise self.error("имя поля")
                key = m.group()
                self.pos = m.end()
            if key in fields or (not depth and self.positional and key in CORE):
                raise ValueError(f"Повтор поля {key}")
            if not self.take("="):
                raise self.error("знак =")
            fields[key] = self.value(depth + 1)
            if depth and self.take("}"):
                return fields
            self.space(mandatory=self.pos < len(self.text))
        if depth:
            raise self.error("конец объекта }")
        return fields

    def document(self, kind):
        if not self.take(kind):
            raise self.error(f"заголовок {kind}")
        self.positional = kind == "P1"
        fields = {}
        if self.positional:
            for field in CORE:
                self.space(mandatory=True)
                if self.text.startswith("-", self.pos) and self.text[
                    self.pos + 1 : self.pos + 2
                ] in ("", " ", "\n", "\t", "\r"):
                    self.pos += 1
                else:
                    fields[field] = self.scalar()
        self.space(mandatory=self.pos < len(self.text))
        return self.mapping(fields, 0)
