"""Малый адаптер языка операций, без доступа к сериям домов и эталонным действиям."""
import json
import random
import sys
from pathlib import Path

from tools.hybrid.gf41 import dialogue, session
from tools.hybrid.gf41.instructions import SYSTEM

WORDS = dict(wood="дерево", metal="металл", brick="кирпич", plaster="штукатурка",
             entry="вход", living="гостиная", kitchen="кухня",
             none="без переплёта", colonial="сетка", casement="вертикальные стойки")
OPS = dict(undo=["Откати изменение", "Верни прошлую версию", "Отмени сделанное"],
           wider=["Полоса пошире", "Расширь акцент на шаг", "Больше отступ"],
           narrower=["Сузь акцент", "Меньше отступ", "На шаг уже полосу"],
           swap=["Фон на место полосы и наоборот", "Обменяй материалы", "Материалы наоборот"],
           refuse=["Передвинь окна", "Добавь этаж", "Удали дверь", "Сделай крышу плоской",
                   "Измени размер окна и отделку"],
           ask=["Фон дерево или кирпич?", "И сетка, и без переплёта одновременно",
                "Не решил, какой материал", "Не знаю, где акцент"])
LABELS = dict(main=["основа", "фон", "стены"], accent=["полоса", "вставка", "акцент"],
              anchor=["где выделить", "место акцента"], grid=["рамы", "переплёт"],
              margin=["отступ в см", "запас по бокам"])


def examples(seed, count):
    rng = random.Random(seed)  # noqa: S311
    pick = rng.choice
    rows = []
    while len(rows) < count:
        a, b = rng.sample(session.MATERIALS, 2)
        state = dict(main=a, accent=b, **{k: pick(session.FIELDS[k])
                                         for k in ("anchor", "margin", "grid")})
        stack = session.initial() + [state]
        op = pick([*OPS, *(["set"]*10)])
        action = dict(op=op)
        if op == "set":
            parts = []
            for key in rng.sample(list(LABELS), pick([1, 1, 2, 3])):
                value = pick([v for v in session.FIELDS[key] if v != state[key]])
                action[key] = value
                parts.append(pick(LABELS[key])+" — "+str(WORDS.get(value, value)))
            phrase = ", ".join(parts)
        else:
            phrase = pick(OPS[op])
        phrase = pick(["Хочу так. ", "", "Прошу. ", "Теперь "])+phrase+pick([".", "!", ""])
        if session.step(stack, action)[1] in session.VALID:
            rows.append((stack, phrase, action))
    return rows


def encode(tok, row):
    stack, phrase, action = row
    messages = [dict(role="system", content=SYSTEM),
                dict(role="user", content=session.prompt(stack, phrase))]
    text = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    prefix = tok.encode(text, add_special_tokens=False)
    answer = tok.encode(json.dumps(action, separators=(",", ":")), add_special_tokens=False)
    answer.append(tok.eos_token_id)
    return prefix+answer, [-100]*len(prefix)+answer


def train(actor, out, generator=examples):
    import torch
    from peft import LoraConfig, TaskType, get_peft_model, prepare_model_for_kbit_training

    torch.manual_seed(860)
    train = [encode(actor.tokenizer, r) for r in generator(860, 240)]
    probe = [encode(actor.tokenizer, r) for r in generator(861, 12)]
    length = max(len(x) for x, _ in train+probe)
    print("max_length", length, flush=True)
    if length > 700:
        raise ValueError(length)
    model = prepare_model_for_kbit_training(
        actor.model, gradient_checkpointing_kwargs={"use_reentrant": False})
    model.config.use_cache = False
    actor.model = model = get_peft_model(model, LoraConfig(
        task_type=TaskType.CAUSAL_LM, r=8, lora_alpha=16, lora_dropout=.05,
        target_modules=["q_proj", "v_proj"]))
    model.print_trainable_parameters()
    params = [p for p in model.parameters() if p.requires_grad]
    optimizer = torch.optim.AdamW(params, lr=.00015)

    def loss(row):
        x, y = [torch.tensor([v], device="cuda") for v in row]
        with torch.amp.autocast("cuda", dtype=torch.bfloat16):
            return model(input_ids=x, labels=y).loss

    @torch.no_grad()
    def check():
        model.eval()
        return sum(loss(r).item() for r in probe)/len(probe)

    stats = dict(before=check(), curve=[])
    model.train()
    for i, row in enumerate(train, 1):
        value = loss(row)
        (value/4).backward()
        if i % 4 == 0:
            norm = torch.nn.utils.clip_grad_norm_(params, 1., error_if_nonfinite=True)
            optimizer.step()
            optimizer.zero_grad(set_to_none=True)
            stats["curve"].append([i, value.item(), norm.item()])
            if i == 4 or i % 40 == 0:
                print(i, value.item(), norm.item(), torch.cuda.max_memory_allocated(), flush=True)
    stats["after"] = check()
    print("probe", stats["before"], stats["after"], flush=True)
    (out/"loss.json").write_text(json.dumps(stats))
    model.save_pretrained(out/"adapter", save_embedding_layers=False)
    model.gradient_checkpointing_disable()
    model.config.use_cache = True


if __name__ == "__main__":
    from tools.hybrid.gf40.agent import Actor

    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    actor = Actor()
    train(actor, folder)
    dialogue.run(actor, dialogue.DEV, folder/"demo", "adapter")
    dialogue.run(actor, json.loads(dialogue.SOURCE.read_text()), folder, "adapter")
