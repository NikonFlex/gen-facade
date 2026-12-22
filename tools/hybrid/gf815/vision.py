"""The GF8.14 evaluator receives no target positions or measured light."""

import contextlib
import functools
import json
import shutil
import subprocess
from pathlib import Path

import torch

from tools.hybrid.gf812 import critic
from tools.hybrid.gf814 import predict, search


def exchange(worker, request):
    worker.stdin.write(json.dumps(request) + "\n")
    worker.stdin.flush()
    return json.loads(worker.stdout.readline())


def detect(model, frame):
    images = tuple(search.load_image(frame[k], frame["box"]) for k in ("source", "image"))
    return predict.recover(model, frame, images)["net"]


@contextlib.contextmanager
def evaluator():
    if (
        critic.digest(search.WEIGHTS)
        != json.loads((search.ROOT / "fit.json").read_text())["sha256"]
    ):
        raise ValueError("Unexpected visual model")
    model = search.network()
    model.load_state_dict(torch.load(search.WEIGHTS, weights_only=True, map_location="cpu"))
    model.eval()
    cmd = [shutil.which("node"), str(Path(__file__).with_name("eyes.mjs"))]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as worker:  # noqa: S603

        @functools.cache
        def judge(house, code):
            frames = exchange(worker, dict(id=house, code=code))
            return exchange(worker, [detect(model, f) for f in frames])

        try:
            yield judge
        finally:
            worker.stdin.close()
    if worker.returncode:
        raise RuntimeError("Visual evaluation failed")
