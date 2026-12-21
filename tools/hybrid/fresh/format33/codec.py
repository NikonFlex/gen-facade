"""Два текстовых представления одной записи. Публичный контракт GenFacade не меняется."""

import json
import math
from functools import lru_cache

import yaml
from yaml.events import AliasEvent, CollectionEndEvent, CollectionStartEvent

from genfacade import config
from genfacade.models.step1_schema import Step1Patch, Step1Response
from genfacade.schema import HouseSpec
from tools.hybrid.fresh.format33 import wire

SCHEMAS = {"P1": Step1Patch, "N1": Step1Patch, "H1": HouseSpec, "R1": Step1Response}


def studio(data):
    """Проверка внешнего контейнера. Вложенный проект остаётся документом студии."""
    if data.get("version") != "2.5":
        raise ValueError("Нужен проект студии версии 2.5")
    if not all(isinstance(data.get(k), dict) for k in ("input", "yard")):
        raise ValueError("Нужны параметры input и участок yard")
    camera = data.get("camera")
    if not (
        isinstance(camera, list)
        and len(camera) == 3
        and all(type(x) in (float, int) and math.isfinite(x) for x in camera)
    ):
        raise ValueError("Для камеры нужны три числа")


@lru_cache(maxsize=1)
def _config():
    return config.load()


def _vocabulary(patch):
    cfg = _config()
    if patch.style is not None and patch.style not in cfg.styles.styles:
        raise ValueError(f"Неизвестный стиль {patch.style}")
    if patch.environment is not None and patch.environment not in cfg.drawing.house3d.environments:
        raise ValueError(f"Неизвестное окружение {patch.environment}")
    if patch.canopy not in (None, "none") and patch.canopy not in cfg.derive.canopy:
        raise ValueError(f"Неизвестный козырёк {patch.canopy}")
    for m in patch.materials.values():
        if m.kind is not None and m.kind not in cfg.library.kinds:
            raise ValueError(f"Неизвестный материал {m.kind}")


def validated(kind, data):
    if not isinstance(data, dict):
        raise ValueError("На верхнем уровне ожидается объект")
    raw = wire.json_text(data)
    wire.limit(raw)
    if kind == "G1":
        studio(data)
    elif kind in SCHEMAS:
        model = SCHEMAS[kind].model_validate_json(raw, strict=True)
        if isinstance(model, Step1Response):
            _vocabulary(model.patch)
        if isinstance(model, Step1Patch):
            _vocabulary(model)
    else:
        raise ValueError("Неизвестный вид документа")
    return data


def compact(kind, data):
    result = wire.write(kind, validated(kind, data))
    wire.limit(result)
    return result


def parse(kind, text):
    wire.limit(text)
    return validated(kind, wire.Reader(text).document(kind))


def _scalar(node):
    # YAML 1.1 превращает on/off, yes/no и даже время в значения других типов.
    s = node.value
    if node.style is None and (s in wire.LITERALS or wire.NUMBER.fullmatch(s)):
        return json.loads(s)
    if node.style is None and not s:
        raise ValueError("Для отсутствующего значения напишите null")
    return s


def _read(node):
    if isinstance(node, yaml.ScalarNode):
        return _scalar(node)
    if isinstance(node, yaml.SequenceNode):
        return [_read(child) for child in node.value]
    obj = {}
    for key, value in node.value:
        if not isinstance(key, yaml.ScalarNode) or not key.value:
            raise ValueError("Ожидается простое имя поля")
        if key.value in obj:
            raise ValueError(f"Повтор поля {key.value}")
        obj[key.value] = _read(value)
    return obj


def _check_events(text):
    depth = 0
    for event in yaml.parse(text, Loader=yaml.BaseLoader):
        if (
            isinstance(event, AliasEvent)
            or getattr(event, "anchor", None)
            or getattr(event, "tag", None)
        ):
            raise ValueError("Ссылки, якоря и явные типы YAML запрещены")
        depth += int(isinstance(event, CollectionStartEvent)) - int(
            isinstance(event, CollectionEndEvent)
        )
        if depth > wire.MAX_DEPTH:
            raise ValueError("Слишком глубокая вложенность")


def load_yaml(text):
    wire.limit(text)
    try:
        _check_events(text)
        tree = yaml.compose(text, Loader=yaml.BaseLoader)
        if tree is None:
            raise ValueError("Пустой документ")
        return _read(tree)
    except yaml.YAMLError as ex:
        raise ValueError(f"Ошибка YAML — {ex}") from ex


def read_yaml(kind, text):
    return validated(kind, load_yaml(text))


class _Dumper(yaml.SafeDumper):
    def ignore_aliases(self, data):
        return True


def _string(dumper, value):
    quoted = (
        not value
        or wire.NUMBER.fullmatch(value)
        or value in wire.LITERALS
        or any(c in value for c in "\n\r\x85\u2028\u2029")
    )
    return dumper.represent_scalar("tag:yaml.org,2002:str", value, style='"' if quoted else None)


_Dumper.add_representer(str, _string)


def render_yaml(kind, data):
    return dump_yaml(validated(kind, data))


def dump_yaml(data, dumper=_Dumper):
    result = yaml.dump(
        data,
        Dumper=dumper,
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
        width=1000,
    ).rstrip()
    wire.limit(result)
    return result
