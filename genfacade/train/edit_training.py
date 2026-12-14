"""Продолжение обучения адаптера для правок одного поля на разных состояниях дома."""

import random
import sys
from pathlib import Path
from typing import Any, cast

from genfacade import config
from genfacade.models.step1_schema import Step1Response
from genfacade.train.step1_corpus import build_records
from genfacade.train.step1_lora import LoraConfig, train_lora
from genfacade.train.step1_records import CorpusRecord, LangKind, ModeKind, write_jsonl

COLORS = {
    "красный": "#b22222", "синий": "#24549a", "белый": "#ffffff", "чёрный": "#151515",
    "зелёный": "#287044", "серый": "#808080", "коричневый": "#75452d", "бежевый": "#e6d5b8",
}
COVERINGS = {
    "roof": {"профнастил": "profiled_sheet", "металлочерепицу": "metal_tile",
             "керамическую черепицу": "tile_roof", "мягкую черепицу": "shingle_roof",
             "ондулин": "ondulin", "фальцевую кровлю": "metal_roof"},
    "main": {"кирпич": "brick", "дерево": "wood", "камень": "stone",
             "бетон": "concrete", "сайдинг": "siding", "клинкер": "clinker"},
}


def commands() -> list[CorpusRecord]:
    """Один целевой атрибут на запрос, без подстановки исходной палитры в ответ."""
    base = build_records(120, seed=175, prefix="train", cfg=config.load())
    states = [cast(dict[str, Any], r.state) for r in base
              if r.state and r.mode == ModeKind.EDIT]
    rng = random.Random(647)  # noqa: S311
    records = []
    for role, noun in (("roof", "крышу"), ("main", "стены"), ("plinth", "цоколь")):
        for field, variants, phrases in (
            ("color", COLORS, ("покрась {} в {} цвет", "перекрась только {} в {}",
                               "давай {} в {} цвет, другие цвета оставь",
                               "можно {} перекрасить в {}?", "хочу {} в {} цвет")),
            ("kind", COVERINGS.get(role, {}), ("замени {} на {}", "на {} давай {}",
                                               "поставь на {} {}", "поменяй {} на {}, цвет оставь",
                                               "для отделки выбери на {} {}", "хочу на {} {}")),
        ):
            for label, value in variants.items():
                for phrase in phrases:
                    prompt = phrase.format(noun, label)
                    state = rng.choice([s for s in states if s["materials"][role][field] != value])
                    item = {role: {field: value}}
                    response = Step1Response.model_validate({
                        "patch": {"materials": item}, "reply": f"Обновил {noun}.",
                    })
                    records.append(CorpusRecord(f"local-{len(records)}", ModeKind.EDIT,
                                                LangKind.RU, state, prompt, response))
    return records


def run(initial: Path, out: Path) -> None:
    records = commands() + build_records(64, seed=617, prefix="train", cfg=config.load())
    out.mkdir(parents=True, exist_ok=False)
    data = out / "commands.jsonl"
    write_jsonl(records, data)
    cfg = LoraConfig(initial_adapter=initial, epochs=1, batch_size=1, grad_accum=4,
                     lr=5e-5, max_seq_len=2048, log_every=16)
    train_lora(data, out, cfg)


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]))
