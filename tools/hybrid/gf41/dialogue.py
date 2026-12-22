"""Три запроса на шаг. Никаких ключей или идентификаторов домов на входе модели."""
import json
import sys
import time
from pathlib import Path

from tools.hybrid.gf41 import session
from tools.hybrid.gf41.instructions import SYSTEM

SOURCE = Path(__file__).with_name("turns.json")
DEV = [
    ["Дом из кирпича, у входа делаем металлическую вставку.", "Верни всё обратно."],
    ["Только сетчатый переплёт на окнах.", "Хочу снести стену."],
]
CHECK = ("Проверь, соответствует ли результат просьбе и не пострадало ли остальное. "
         "Верни заново один итоговый JSON операции для исходного состояния.")
REVIEW = ("Ты критик, не исполнитель. По инструкции ниже и предложенной операции "
          "дай короткий совет о несоответствии запросу или скажи ОК. Не пиши JSON.\n")


def generate(actor, questions, seed, system=SYSTEM, limit=96, sample=True):
    import torch

    tokenizer = actor.tokenizer
    texts = [tokenizer.apply_chat_template(
        [dict(role="system", content=system), dict(role="user", content=p)],
        tokenize=False, add_generation_prompt=True) for p in questions]
    inputs = tokenizer(texts, padding=True, return_tensors="pt").to("cuda")
    torch.manual_seed(seed)
    t0 = time.monotonic()
    options = dict(temperature=.6, top_p=.9, top_k=20) if sample else {}
    with torch.inference_mode(), torch.amp.autocast("cuda", dtype=torch.bfloat16):
        out = actor.model.generate(**inputs, max_new_tokens=limit, do_sample=sample,
                                   pad_token_id=tokenizer.pad_token_id, **options)
    ids = out[:, inputs["input_ids"].shape[1]:].tolist()
    answers = tokenizer.batch_decode(ids, skip_special_tokens=True)
    stats = []
    for text, tokens in zip(answers, ids, strict=True):
        end = next((i for i, t in enumerate(tokens) if t in (
            tokenizer.pad_token_id, tokenizer.eos_token_id)), len(tokens))
        stats.append(dict(raw=text, truncated=end == limit, completion=end))
    print(seed, len(texts), len(ids[0]), round(time.monotonic()-t0, 2), flush=True)
    return stats


def batch_run(actor, questions, states, seed, arm):
    if arm in ("greedy", "plain", "bare"):
        from tools.hybrid.gf41.contrast import batch
        return batch(actor, questions, states, seed, arm)
    if arm == "router":
        from tools.hybrid.gf41.router import batch
        return batch(actor, questions, states, seed)
    q = [session.prompt(s, text) for s, text in zip(states, questions, strict=True)]
    first = generate(actor, q, seed)
    if arm in ("one", "adapter"):
        return [[r] for r in first]
    observed = [p+"\n"+session.feedback(s, r["raw"])
                for p, s, r in zip(q, states, first, strict=True)]
    if arm == "critic":
        second = generate(actor, observed, seed+1, REVIEW+SYSTEM, 144)
        end = [p+"\nСовет критика: "+r["raw"]+"\n"+CHECK
               for p, r in zip(observed, second, strict=True)]
    elif arm == "guided":
        second = generate(actor, [p+"\n"+CHECK for p in observed], seed+1)
        end = [p+"\n"+session.feedback(s, r["raw"])+"\n"+CHECK
               for p, s, r in zip(observed, states, second, strict=True)]
    else:
        second = generate(actor, q, seed+1)
        end = q
    third = generate(actor, end, seed+2)
    return [list(h) for h in zip(first, second, third, strict=True)]


def run(actor, scripts, folder, arm):
    folder.mkdir(parents=True, exist_ok=True)
    result = [[] for _ in scripts]
    stacks = [session.initial() for _ in scripts]
    for turn, texts in enumerate(zip(*scripts, strict=True)):
        for start in range(0, len(texts), 4):
            seed = 411000+turn*100+start*3
            chunk = slice(start, start+4)
            batch = batch_run(actor, texts[chunk], stacks[chunk], seed, arm)
            if turn == start == 0 and not any(session.read(h[-1]["raw"]) for h in batch):
                raise ValueError(f"{arm} нет JSON в стартовом пакете")
            for i, h in enumerate(batch, start):
                stacks[i], status = session.step(stacks[i], session.read(h[-1]["raw"]))
                result[i].append(dict(history=h, status=status, state=stacks[i][-1]))
        (folder/f"{arm}.json").write_text(json.dumps(result, ensure_ascii=False))
    return result


if __name__ == "__main__":
    from tools.hybrid.gf40.agent import Actor

    folder = Path(sys.argv[1])
    actor = Actor()
    for arm in ("one", "retry", "guided", "critic"):
        demo = run(actor, DEV, folder/"demo", arm)
        print(arm, [[r["status"] for r in d] for d in demo], flush=True)
        if "--dev" not in sys.argv:
            run(actor, json.loads(SOURCE.read_text()), folder, arm)
