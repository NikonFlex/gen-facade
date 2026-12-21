"""Два входных синтаксиса. Результат генератора сюда не подмешивается."""

import json
from pathlib import Path

from tools.hybrid.fresh.format33 import codec, wire

HERE = Path(__file__).parent
FIELDS = [line.split("\t") for line in (HERE / "fields.tsv").read_text().splitlines()]
BY_NAME = {name: group for group, name, _ in FIELDS}
GROUPS = list(dict.fromkeys(BY_NAME.values()))
SURFACES = {0: "ровно", 1: "подъём", -1: "спуск"}
YARD = {"house", "plot", "garden", "grade", "priority", "day", "front", "view", "row"}
if len(BY_NAME) != len(FIELDS):
    raise ValueError("Повтор параметра в справочнике")


def _safe(value, depth=0):
    if depth > wire.MAX_DEPTH:
        raise ValueError("Слишком глубокая вложенность")
    if isinstance(value, dict):
        for k, v in value.items():
            if not k or k in {"__proto__", "prototype", "constructor"}:
                raise ValueError("Недопустимый ключ")
            _safe(v, depth + 1)
    if isinstance(value, list):
        for v in value:
            _safe(v, depth + 1)
    if type(value) is int and abs(value) > 2**53 - 1:
        raise ValueError("Целое вне точного диапазона студии")


def _keys(data, permitted):
    if not isinstance(data, dict):
        raise ValueError("Ожидается словарь полей")
    extra = data.keys() - set(permitted)
    if extra:
        raise ValueError("Неизвестные поля: " + ", ".join(sorted(extra)))


def validate(kind, data):
    _safe(data)
    if kind == "G1":
        codec.validated(kind, data)
        _keys(data, {"version", "input", "yard", "camera", "focus"})
        _keys(data["yard"], YARD)
        if type(data.get("focus")) is not bool or YARD - {"row"} - data["yard"].keys():
            raise ValueError("Неполный проект студии")
        y = data["yard"]
        if any(type(y[k]) is not int for k in ("grade", "plot", "day", "front")) or (
            "row" in y and (type(y["row"]) is not int or y["row"] < 0)
        ):
            raise ValueError("Нужны целые значения параметров участка")
        if y["grade"] not in SURFACES or not isinstance(y["garden"], str):
            raise ValueError("Проверьте сад и перепад участка")
        _keys(data["input"], BY_NAME)
    elif kind == "I1":
        _keys(data, BY_NAME)
    else:
        raise ValueError("Неизвестная версия, нужен G1 или I1")
    wire.limit(wire.json_text(data))
    return kind, data


def group(kind, data):
    validate(kind, data)
    inp = data if kind == "I1" else data["input"]
    doc = {"document": kind}
    for section, name, _ in FIELDS:
        if name in inp:
            doc.setdefault(section, {})[name] = inp[name]
    if kind == "G1":
        y = data["yard"].copy()
        y["terrain"] = SURFACES[y.pop("grade")]
        if "row" in y:
            y["place"] = y.pop("row") + 1
        doc["garden"] = y
        doc["view"] = {"camera": data["camera"], "focus": data["focus"]}
    return doc


def ungroup(doc):
    _keys(doc, {"document", *GROUPS, "garden", "view"})
    kind = doc.get("document")
    data = {}
    for section in GROUPS:
        values = doc.get(section, {})
        _keys(values, [k for k, v in BY_NAME.items() if v == section])
        data.update(values)
    if kind == "I1":
        if "garden" in doc or "view" in doc:
            raise ValueError("У входа I1 нет сада и камеры")
    else:
        view = doc.get("view")
        _keys(view, {"camera", "focus"})
        _keys(doc.get("garden"), (YARD - {"grade", "row"}) | {"terrain", "place"})
        y = doc["garden"].copy()
        terrain = y.pop("terrain", None)
        if terrain not in SURFACES.values():
            raise ValueError("Рельеф сада: ровно, подъём или спуск")
        y["grade"] = next(i for i, label in SURFACES.items() if label == terrain)
        if "place" in y:
            if type(y["place"]) is not int or y["place"] < 1:
                raise ValueError("Нумерация площадок с единицы")
            y["row"] = y.pop("place") - 1
        data = {"version": "2.5", "input": data, "yard": y, **view}
    return validate(kind, data)


def unique(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("Повтор ключа JSON")
    return result


def parse(source, text):
    wire.limit(text)
    if source == "yaml":
        return ungroup(codec.load_yaml(text))
    if source == "compact":
        kind = text.strip()[:2]
        return validate(kind, wire.Reader(text).document(kind))
    if source == "project":
        data = json.loads(text, object_pairs_hook=unique)
        if not isinstance(data, dict):
            raise ValueError("Нужен объект проекта")
        return validate("G1" if "version" in data else "I1", data)
    raise ValueError("Неизвестный формат")


class SceneDumper(codec._Dumper):
    """Точки, габариты, номера и камера читаются на одной строке."""

    def represent_sequence(self, tag, sequence, flow_style=None):
        inline = len(sequence) <= 24 and all(type(x) in (int, float) for x in sequence)
        return super().represent_sequence(tag, sequence, flow_style=inline)


def forms(kind, data):
    obj = group(kind, data)
    result = {"yaml": codec.dump_yaml(obj, SceneDumper), "compact": wire.write(kind, data)}
    for source, text in result.items():
        name, restored = parse(source, text)
        if name != kind or wire.json_text(data) != wire.json_text(restored):
            raise ValueError("Потери при повторном разборе")
        if wire.write(kind, restored) != result["compact"]:
            raise ValueError("Повторная запись не совпадает")
    return result
