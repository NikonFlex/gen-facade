"""gf#860. Измеряем цену обратной связи при общем первом вызове."""
import json
import random
import sys
import time
from pathlib import Path

import torch

from genfacade.models.step1_lora import Step1Predictor
from tools.hybrid.gf40 import envelope
from tools.hybrid.gf40.transfer import DEV

K = 4
BATCH = 4
SEED = 391000
SYSTEM = """Ты проектируешь фасады. Верни только один JSON без markdown и пояснений.
Функция отделки требует ровно 5 полей. main и accent — коды материалов.
plaster = светлая штукатурка, wood = дерево, brick = кирпич, metal = тёмный металл.
grid — переплёт окон: none без линий, casement только вертикали, colonial сетка.
anchor — код одного проёма P... из таблицы. margin — целое число сантиметров,
добавляемых С КАЖДОЙ СТОРОНЫ от этого проёма. Выбери из 20,45,80,120,180,260.
Акцент занимает всю высоту стены. Площадь примерно (ширина+2*margin/100)*высота
минус проёмы. Инструмент расширит полосу до края задетых окон, обрежет по углу.
Если вычисленная площадь мала, увеличь margin, если велика, уменьши.
Формат {"main":"...","accent":"...","grid":"...","anchor":"P...","margin":число}."""
CRITIC = "Ты независимый проверяющий фасада. Дай короткий совет по выбору полей и отступа."


def question(task, reverse=False):
    height = task.base.spec.eaves_m - task.base.spec.plinth_m
    table = []
    for key, (side, e, use) in task.anchors.items():
        wall = next(f.side for f in task.base.facades if f.side.index == side)
        table.append(f"{key} {use} {e.w_m:.2f} {e.h_m:.2f} {wall.length_m:.2f}")
    if reverse:
        table.reverse()
    return (f"{task.request}\nВысота стен {height:.2f} м. entry=главный вход, living=гостиная."
            "\nКод назначение ширина высота длина_стены (м)\n" + "\n".join(table))


def parse(text):
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def record(task, action):
    return {"action": action, **envelope.assess(task, action)}


def best(history):
    return max(history, key=lambda a: a["score"])


def feedback(history):
    rows = []
    for trial in history:
        proposal = json.dumps(trial["action"], ensure_ascii=False)
        if "error" in trial:
            rows.append(f"{proposal} → формат не принят")
        else:
            rows.append(f"{proposal} → {trial['area']} м², нарушения: {trial['violations']}")
    return "\nИзмерения инструмента:\n" + "\n".join(rows) + "\nВерни полный JSON."


class Actor:
    def __init__(self):
        if not torch.cuda.is_available():
            raise RuntimeError("Требуется CUDA, подмена запрещена")
        self.model, self.tokenizer = Step1Predictor()._ensure_loaded()
        self.tokenizer.padding_side = "left"
        print(self.model.config.name_or_path, self.model.config._commit_hash, flush=True)

    def call(self, prompts, seed, system=SYSTEM):
        torch.manual_seed(seed)
        start = time.monotonic()
        chats = [[dict(role="system", content=system), dict(role="user", content=p)]
                 for p in prompts]
        texts = [self.tokenizer.apply_chat_template(c, tokenize=False, add_generation_prompt=True)
                 for c in chats]
        inputs = self.tokenizer(texts, padding=True, return_tensors="pt").to("cuda")
        length = inputs["input_ids"].shape[1]
        with torch.inference_mode(), torch.amp.autocast("cuda", dtype=torch.bfloat16):
            tokens = self.model.generate(**inputs, max_new_tokens=96, do_sample=True,
                                         temperature=.65, top_p=.9, top_k=20,
                                         pad_token_id=self.tokenizer.pad_token_id)
        answers = self.tokenizer.batch_decode(tokens[:, length:], skip_special_tokens=True)
        print(seed, length, "→", tokens.shape[1]-length, round(time.monotonic()-start, 2))
        return answers


def propose(tasks, texts):
    return [dict(record(t, parse(s)), raw=s) for t, s in zip(tasks, texts, strict=True)]


def four(tasks, actor, seed):
    prompts = [question(t) for t in tasks]
    first = propose(tasks, actor.call(prompts, seed))
    plain, guided = [[v] for v in first], [[v] for v in first]
    for k in range(1, K):
        for history, show in ((plain, False), (guided, True)):
            batch = [p + (feedback(h) if show else "")
                     for p, h in zip(prompts, history, strict=True)]
            got = propose(tasks, actor.call(batch, seed+k))
            for h, row in zip(history, got, strict=True):
                h.append(row)
    return plain, guided


def critique(tasks, actor, history, seed):
    prompts = [question(t) + feedback(h[:2]) for t, h in zip(tasks, history, strict=True)]
    comments = actor.call([SYSTEM + "\n" + p for p in prompts], seed+2, CRITIC)
    revised = [p + "\nСовет критика: " + c for p, c in zip(prompts, comments, strict=True)]
    last = propose(tasks, actor.call(revised, seed+3))
    return [(h[:2]+[dict(v, advice=c)]) for h, c, v in zip(history, comments, last, strict=True)]


def random_search(task, seed):
    rng = random.Random(seed)  # noqa: S311 — воспроизводимый контроль
    return [record(task, dict(anchor=rng.choice(list(task.anchors)),
                              main=rng.choice(list(envelope.PALETTE)),
                              accent=rng.choice(list(envelope.PALETTE)),
                              grid=rng.choice(envelope.GRIDS),
                              margin=rng.choice(envelope.MARGINS))) for _ in range(K)]


def experiment(actor, tasks, folder, seed):
    start = time.monotonic()
    plain, guided = four(tasks, actor, seed)
    critic = critique(tasks, actor, guided, seed)
    reverse = propose(tasks, actor.call([question(t, True) for t in tasks], seed))
    for i, t in enumerate(tasks):
        arms = dict(plain=plain[i], guided=guided[i], critic=critic[i],
                    reversed=[reverse[i]], random=random_search(t, seed+i))
        report = dict(prompt=question(t), seed=seed, arms=arms, batch_sec=time.monotonic()-start)
        (folder/f"{t.name}.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
        print(t.name, [best(h)["score"] for h in arms.values()], flush=True)
    return sum("error" not in a for h in plain for a in h)


def run(folder, stage):
    ctx = envelope.prepare(folder/"input")
    actor = Actor()
    names = DEV if stage == "dev" else sorted(k for k, v in ctx[1].items() if v == "val")
    tasks = [t for n in names for t in envelope.briefs(ctx, n)]
    for i in range(0, len(tasks), BATCH):
        count = experiment(actor, tasks[i:i+BATCH], folder, SEED+100*i)
        if not count:
            raise ValueError("нет разобранных предложений в пакете, остановка")


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2])
