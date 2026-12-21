"""Общий эксперимент на 17 новых контурах. В запросах нет правильных действий."""
import json
import sys
from pathlib import Path

from genfacade import config
from genfacade.datasets import store
from genfacade.schema import Mode, Source
from genfacade.snap import snap
from genfacade.train import evaluate, tokens
from tools.hybrid.gf40 import agent, envelope, visual

INPUT = Path(__file__).with_name("requests.json")
OUTPUT = Path("outputs/pipeline/series/actions.json")
FOLLOW = Path("outputs/follow/series/actions.json")
ROLE = agent.SYSTEM.replace("код одного проёма P... из таблицы",
                            "назначение entry, living или kitchen. "
                            "Код выберет инструмент по ширине и номеру")
FUNCTION = ROLE.replace('"anchor":"P..."', '"anchor":"..."')
PARSE = """Переведи запрос в JSON. Верни только четыре поля. Отступ считает программа.
main — фон, accent — материал вокруг проёма.
Материалы: штукатурка=plaster, дерево=wood, кирпич=brick, металл=metal.
anchor — гостиная=living, кухня=kitchen, главный вход=entry.
grid — без делений=none, вертикальные деления=casement, равномерная сетка=colonial.
Формат {"main":"...","accent":"...","anchor":"...","grid":"..."}."""
ROOT = Path("outputs/hold/work")
ROOMS = ("living", "kitchen", "entry")
LABELS = ("самого широкого окна гостиной", "самого широкого окна кухни", "главного входа")
NAMES = dict(plaster="штукатурка", wood="дерево", brick="кирпич", metal="металл")
GRID = ("без делений", "вертикальные деления", "равномерная сетка")


def resolve(points, role):
    candidates = [(round(e.w_m, 2), -int(k[1:]), k) for k, (_, e, use) in points.items()
                  if use == role]
    return max(candidates)[2] if candidates else None


def tasks():
    cfg = config.load()
    rows = json.loads(Path("outputs/rotation/adapted.json").read_text())["rows"]
    for i, row in enumerate(r for r in rows if r["mode"] == Mode.WITH_OPENINGS):
        name = row["id"][3:]
        original = store.read(ROOT, Source.SYNTHETIC, name).sheet
        bare = evaluate._as_input(original, Mode.WITH_OPENINGS)
        case = evaluate.Case(name, Mode.WITH_OPENINGS, [], [], bare)
        judged = evaluate.judge(row["answer"], case, tokens.vocabulary(cfg), cfg)
        base = snap(judged.sheet, cfg.checks)
        obs = json.loads((ROOT/"houses"/name/"observed.json").read_text())
        points = envelope.anchors(base, obs["geometry"]["c"]["rooms"])
        for j in range(2):
            k = i*2+j
            role = (i+j) % 3
            anchor = resolve(points, ROOMS[role])
            side, opening, _ = points[anchor]
            facade = next(f for f in base.facades if f.side.index == side)
            margin = envelope.MARGINS[k % 6]
            area = envelope.net(facade, envelope.region(facade, base.spec, opening, margin))
            limits = round(area*.9, 2), round(area*1.1, 2)
            main, accent = list(NAMES)[k % 4], list(NAMES)[(k+1+i%3) % 4]
            grid = (i//3+j) % 3
            text = (f"Фон — {NAMES[main]}, вокруг {LABELS[role]} — {NAMES[accent]}. "
                    f"Окна первого этажа сравни по ширине, при равенстве бери меньший номер. "
                    f"На всех окнах {GRID[grid]}. Акцент без проёмов {limits[0]}–{limits[1]} м².")
            ref = dict(main=main, accent=accent, grid=envelope.GRIDS[grid],
                       anchor=anchor, margin=margin)
            yield envelope.Task(f"r1-{name}-{j}", base, cfg, points, text, ref, limits)


def question(t):
    return agent.question(t).replace("living=гостиная.", "living=гостиная, kitchen=кухня.")


def prepare():
    data = {}
    for task in tasks():
        if not envelope.assess(task, task.witness)["success"]:
            raise ValueError(task.name)
        data[task.name] = question(task)
    if len(data) != 34:
        raise ValueError(len(data))
    INPUT.write_text(json.dumps(data, ensure_ascii=False, indent=2))


def infer(folder):
    folder.mkdir(parents=True)
    prompts = json.loads(INPUT.read_text())
    actor = agent.Actor()
    result = {}
    arms = (("id", agent.SYSTEM), ("role", ROLE))
    if "--follow" in sys.argv:
        arms = (("format", FUNCTION), ("short", FUNCTION), ("parse", PARSE))
    for start in range(0, len(prompts), 4):
        keys = list(prompts)[start:start+4]
        for branch, instructions in arms:
            batch = [prompts[k] for k in keys]
            if branch in ("short", "parse"):
                batch = [p.split("\nКод")[0] for p in batch]
            answers = actor.call(batch, 401000+start, instructions)
            if not any(isinstance(agent.parse(a), dict) for a in answers):
                raise ValueError((branch, answers))
            for k, a in zip(keys, answers, strict=True):
                result.setdefault(k, {})[branch] = a
        (folder/"actions.json").write_text(json.dumps(result, ensure_ascii=False))


def decode(task, branch, raw):
    action = agent.parse(raw)
    if branch == "parse" and isinstance(action, dict):
        if set(action) == {"main", "accent", "anchor", "grid"}:
            action["margin"] = 80
        else:
            action = None
    if branch != "id" and isinstance(action, dict):
        action["anchor"] = resolve(task.anchors, action.get("anchor"))
    return action


def evaluate_actions():
    prompts = json.loads(INPUT.read_text())
    data = json.loads(OUTPUT.read_text())
    if FOLLOW.exists():
        for name, result in json.loads(FOLLOW.read_text()).items():
            data[name].update(result)
    records = {}
    for task in tasks():
        key = task.name
        if question(task) != prompts[key]:
            raise ValueError(key)
        visual.save(key, task.base, task.cfg)
        rec = dict(request=task.request, goal=task.witness, prompt=prompts[key], arms={})
        for branch in data[key]:
            raw = data[key][branch]
            action = decode(task, branch, raw)
            history = agent.search(task, dict(agent.record(task, action), raw=raw))
            rec["arms"][branch] = history
            for i, step in enumerate(history):
                if step.get("safe"):
                    step["image"] = f"{key}-{branch}-{i}"
                    visual.save(step["image"], envelope.draw(task, step["action"]), task.cfg)
        records[key] = rec
        print(key, [h[-1]["success"] for h in rec["arms"].values()], flush=True)
    (visual.SITE/"pipeline.json").write_text(json.dumps(records, ensure_ascii=False))


if __name__ == "__main__":
    if sys.argv[1] == "prepare":
        prepare()
    elif sys.argv[1] == "infer":
        infer(Path(sys.argv[2]))
    else:
        evaluate_actions()
