"""Обучение компактной модели для редактора. Метрика — точный класс на новых фразах."""

import json
import sys
from pathlib import Path

import numpy

from genfacade.models.edit_intent import IntentModel, features
from genfacade.train.edit_training import commands

GROUPS = {
    "roof.color": ["сменить оттенок крыши", "перекрась кровлю", "другой цвет крыши",
                   "кровля пусть станет графитовой", "крышу хочу темнее"],
    "roof.kind": ["измени покрытие крыши", "другой материал кровли", "замени кровельный материал",
                  "на крышу нужен профлист", "крышу надо перекрыть"],
    "main.color": ["фасад посветлее", "цвет стен другой", "сделай стены темнее",
                   "измени оттенок дома", "новый цвет фасада"],
    "main.kind": ["другая облицовка стен", "материал фасада замени", "обшей стены деревом",
                  "заменить материал стен", "кирпичный фасад"],
    "plinth.color": ["заменить оттенок цоколя", "цоколь посветлее", "цоколь чёрный"],
    "door.color": ["дверь потемнее", "смени цвет двери", "выкрасить входную дверь",
                   "перекрась дверь в красный", "хочу белую дверь", "другой цвет входной двери"],
    "shutters.on": ["добавить ставни", "поставь на окна ставни", "ставни нужны на каждом окне",
                    "хочу окна со ставнями", "всем окнам нужны ставни", "сделать ставни"],
    "shutters.off": ["без ставен", "убрать ставни", "снять ставни", "удали ставни с окон",
                     "избавься от ставен", "не хочу ставни"],
    "palette": ["измени палитру", "новая цветовая гамма", "поменять палитру всего дома",
                "смени цветовую схему", "хочу другие цвета дома"],
    "other": ["крыша двускатная", "добавь ещё этаж", "добавить окно", "дорисуй дверь",
              "сделать другой тип двери", "убери навес", "установи наличники", "убери водосток",
              "дом в стиле шале", "монтаж крыльца", "привет", "измени форму крыши",
              "поменяй уклон кровли", "верни старую крышу", "удали окно", "уменьши окна"],
}
HOLDOUT = {
    "roof.color": ["Цвет крыши теперь #28456a", "Можешь выкрасить кровлю в синий?",
                   "у крыши сделай цвет светлее"],
    "main.color": ["По стенам нужен зелёный, пожалуйста", "покрась фасад белой краской"],
    "plinth.color": ["Сделай цоколь красным", "У цоколя цвет какой-то бледный, затемни"],
    "roof.kind": ["Хочу покрыть крышу профлистом", "Уложи металлочерепицу вместо текущей кровли",
                  "На крыше хочу натуральную черепицу"],
    "main.kind": ["Облицовку стен замени кирпичом", "Давай стены из дерева"],
    "door.color": ["Входную дверь покрасить в синий", "Как насчёт красной двери?"],
    "shutters.on": ["Снабди окна ставнями", "повесь пару ставен"],
    "shutters.off": ["Убери ставни со всех окон", "сними с окон все ставни"],
    "palette": ["подбери совершенно иную палитру", "обновим гамму дома"],
    "other": ["Сделай дом двухэтажным", "Нужна вальмовая крыша", "Отключи водостоки",
              "Добавь один дымоход"],
}


def corpus() -> dict[str, str]:
    rows = {prefix + phrase + suffix: kind for kind, phrases in GROUPS.items()
            for phrase in phrases for prefix in ("", "давай ", "можешь ", "прошу ")
            for suffix in ("", ", остальное сохрани", " пожалуйста")}
    for r in commands():
        (role, material), = r.response.patch.materials.items()
        rows[r.prompt] = role.value + (".color" if material.color else ".kind")
    return rows


def train(folder: Path) -> None:
    rows = corpus()
    if any(p.lower() in rows for phrases in HOLDOUT.values() for p in phrases):
        raise ValueError("Пересечение с проверкой")
    classes = sorted(GROUPS)
    grams = [features(p) for p in rows]
    terms = sorted({t for example in grams for t in example})
    index = {t: i for i, t in enumerate(terms)}
    x = numpy.zeros((len(rows), len(terms)), dtype=numpy.float32)
    for i, example in enumerate(grams):
        x[i, [index[t] for t in example]] = 1 / numpy.sqrt(len(example))
    y = numpy.eye(len(classes), dtype=numpy.float32)[[classes.index(k) for k in rows.values()]]
    w = numpy.zeros((len(terms), len(classes)), dtype=numpy.float32)
    for _ in range(250):
        z = x @ w
        p = numpy.exp(z-z.max(axis=1, keepdims=True))
        w -= 20 * (x.T @ (p / p.sum(axis=1, keepdims=True) - y) / len(rows) + .00008*w)
    folder.mkdir(exist_ok=True, parents=True)
    file = folder / "editor.npz"
    numpy.savez_compressed(file, terms=terms, classes=classes, weights=w)
    model = IntentModel(file)
    results = [(p, k, *model.predict(p)) for k, prompts in HOLDOUT.items() for p in prompts]
    print(len(rows), len(terms), sum(k == pred for _, k, pred, _ in results), "/", len(results))
    for name, data in (("train", rows), ("holdout", results)):
        (folder / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    train(Path(sys.argv[1]))
