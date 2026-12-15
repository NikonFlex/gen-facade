"""Сравнить сырые ответы двух адаптеров до правил редактирования Studio."""

import json
import sys
from pathlib import Path

from genfacade.models.step1_lora import Step1Predictor, parse_step1_json
from genfacade.schema import Trim
from genfacade.train.edit_training import commands

# Ручные формулировки, отдельно от шаблонов train. Для оттенков проверяем канал.
CASES = (
    ("Хочу красную крышу, дом больше не трогай", "roof.color", "red"),
    ("Можешь выкрасить кровлю в синий?", "roof.color", "blue"),
    ("Цвет крыши теперь #28456a", "roof.color", "#28456a"),
    ("По стенам нужен зелёный, пожалуйста", "main.color", "green"),
    ("Сделай цоколь красным", "plinth.color", "red"),
    ("Облицовку стен замени кирпичом", "main.kind", "brick"),
    ("Давай стены из дерева", "main.kind", "wood"),
    ("Хочу покрыть крышу профлистом", "roof.kind", "profiled_sheet"),
    ("Уложи металлочерепицу вместо текущей кровли", "roof.kind", "metal_tile"),
    ("На крыше хочу натуральную черепицу", "roof.kind", "tile_roof"),
    ("Снабди окна ставнями", "shutters", True),
    ("Убери ставни со всех окон", "shutters", False),
    ("Сделай дом двухэтажным", "floors", 2),
    ("Нужна вальмовая крыша", "roof_kind", "hip"),
    ("Отключи водостоки", "gutters", False),
    ("Добавь один дымоход", "chimneys", 1),
)


def matches(actual: object, expected: object) -> bool:
    channels = ("red", "green", "blue")
    if expected not in channels:
        return actual == expected
    if not isinstance(actual, str) or not actual.startswith("#"):
        return False
    rgb = list(bytes.fromhex(actual[1:]))
    channel = rgb.pop(channels.index(str(expected)))
    return channel >= max(rgb) + 25


def evaluate(adapter: Path) -> None:
    model = Step1Predictor(adapter)
    state = commands()[0].state
    if not state:
        raise ValueError("Для сравнения нужен дом")
    state.update(shutters=False, floors=1, roof_kind="gable", gutters=True, chimneys=0)
    if not isinstance(state["materials"], dict):
        raise ValueError("Дом без палитры")
    state["materials"]["roof"] = {"kind": "ondulin", "color": "#333333"}
    state["materials"]["main"] = {"kind": "plaster", "color": "#bbbbbb"}
    items: list[tuple[str, dict[str, object] | None]] = [
        (p, {**state, "shutters": value is False and key == Trim.SHUTTERS})
             for p, key, value in CASES]
    results = model.generate_batch(items, batch_size=4)
    correct = exact = 0
    for (prompt, key, value), (text, _) in zip(CASES, results, strict=True):
        response = parse_step1_json(text)
        fields = {}
        if response:
            fields = response.patch.model_dump(mode="json", exclude_none=True)
            for role, props in fields.pop("materials", {}).items():
                fields.update({f"{role}.{name}": v for name, v in props.items()})
        ok = matches(fields.get(key), value)
        clean = bool(ok and len(fields) == 1 and response and not response.wall_ops
                     and not response.unsupported)
        correct += ok
        exact += clean
        print(json.dumps([prompt, fields, ok, clean], ensure_ascii=False))
    print("SCORE", adapter.name, correct, exact, len(CASES), flush=True)
    regression(model, state)
    model.unload()


def regression(model: Step1Predictor, state: dict[str, object]) -> None:
    items: list[tuple[str, dict[str, object] | None]] = [
        ("Двухэтажный дом в стиле шале", None),
        ("Одноэтажный дом с двускатной крышей", None),
        ("Хочу два этажа и вальмовую крышу", None),
        ("Сделай стены деревянными, а крышу красной", state),
        ("Замени материал стен на кирпич и покрась стены в зелёный цвет", state),
        ("Пусть кровля станет синей, а фасад каменным", state),
        ("Белый цоколь и профлист на крыше", state),
        ("На стены кирпич, на крышу черепицу", state),
    ]
    for (prompt, _), (text, _) in zip(items, model.generate_batch(items, 4), strict=True):
        response = parse_step1_json(text)
        print("REGRESSION", prompt, response.patch.model_dump_json(exclude_none=True)
              if response else "invalid", flush=True)


if __name__ == "__main__":
    for directory in sys.argv[1:]:
        evaluate(Path(directory))
