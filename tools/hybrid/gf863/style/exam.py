"""One locked exam, no fitting. Export logits, facade drawings and per-house predictions."""

import json

import torch

from tools.hybrid.gf862.core import drawing, inputs, predict, verifier

from .. import transport
from . import data, models, train

OUT = data.OUT
SHIFT = "shift"
CHANGED = "changed"


def read(name):
    return json.loads((OUT / name).read_text())


def load(name, model):
    model.load_state_dict(torch.load(OUT / f"{name}.pt", map_location="cpu", weights_only=True))
    return model.eval()


def stats(name):
    return tuple(torch.tensor(x) for x in read("stats.json")[name])


def probe(rows, name):
    m = load(name, models.Encoder())
    z = m.encoder(models.pack([r["style"] for r in rows]))
    mu, sd, _, _ = stats(name)
    out = {"z": z.tolist(), "direct": m.style(z).argmax(1).tolist()}
    for kind in ("linear", "mlp"):
        path = name + "_" + kind
        head = load(path, train.head(path))
        out[kind] = models.decode_probe(head((z - mu) / sd), stats("ds"))
    return out


def evaluate(rows):
    y = {k: v.tolist() for k, v in models.targets(rows).items()}
    output = dict(ids=[r["id"] for r in rows], y=y, pairs={})
    for name in ("plain", "grl"):
        output[name] = probe(rows, name)
    for mode in (*data.MODES, SHIFT):
        shift = mode == SHIFT
        key = data.MODES[1] if shift else mode
        model = load("pair_" + key, models.Contrast())
        output["pairs"][mode] = [
            model(*models.pair_batch(rows[j::8], key, shift)).tolist() for j in range(8)
        ]
    return output


def context(refs):
    encoder = load("grl", models.Encoder())
    styles = [[data.style_side(w) for w in ref["walls"]] for ref in refs]
    z = encoder.encoder(models.pack(styles))
    g = torch.tensor([data.glass(r["walls"]) for r in refs])
    return models.controls(z, g, stats("grl"))


def draw(m, p, c, seed):
    tokens = predict.draw(m, [(p, c)] * 4, seed)
    result = []
    for t in tokens:
        walls = drawing.decode(p, t, "multi")
        result.append(dict(tokens=t, walls=walls, metrics=verifier.verify(p, walls)))
    return result


def compare(samples, ref, store):
    target = ref["walls"]
    for s in samples:
        w = s["walls"]
        s["distance"] = store.compare(w, target)
        s["rotated"] = transport.fgw.distance(w, target[1:] + target[:1])
        s["canonical"] = transport.invariant(w, target)
        s["glass"] = data.glass(w)
        s["gap"] = abs(s["glass"] - data.glass(target))


def transfer(plans, refs, assignment):
    vectors = context(refs)
    nets = {arm: load("gen_" + arm, train.generator()) for arm in vectors}
    for i, (p, (a, b)) in enumerate(zip(plans, assignment, strict=True)):
        store = transport.Witness()
        item = dict(id=p["id"], ref=a, other=b, seed=8636000 + i, arms={})
        for name in (*nets, CHANGED):
            key = "z" if name == CHANGED else name
            v = vectors[key][b if name == CHANGED else a].tolist()
            samples = draw(nets[key], p, v, item["seed"])
            compare(samples, refs[a], store)
            item["arms"][name] = dict(context=v, samples=samples)
        store.dump(OUT / f"house{i:02}.npz")
        inputs.store(OUT / f"house{i:02}.json", item)
        print(i, flush=True)


def check_weights():
    for path, sha in read("trained.json").items():
        if inputs.digest(OUT / path) != sha:
            raise ValueError(path)


@torch.inference_mode()
def main():
    torch.set_num_threads(1)
    check_weights()
    if (OUT / "panel.json").exists():
        raise FileExistsError("Panel already evaluated")
    plans = data.load("exam")
    train_plans = data.load("base")
    refs = data.references(train_plans)
    if len(refs) != 44 or len(plans) != 48:
        raise ValueError("Panel size")
    assignment = list(data.assign(refs, plans))
    inputs.store(
        OUT / "panel.json",
        dict(
            refs=refs,
            assignment=assignment,
            ids=list(map(inputs.identify, plans)),
            exam=inputs.digest(data.BASE / "exam.json"),
        ),
    )
    inputs.store(OUT / "diagnostics.json", evaluate(data.records(plans)))
    transfer(plans, refs, assignment)


if __name__ == "__main__":
    main()
