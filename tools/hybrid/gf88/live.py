"""Use the trained policy directly against the JS engine, without a trial table."""

import argparse
import functools
import json
import shutil
import subprocess
from pathlib import Path

import torch

from tools.hybrid.gf88 import network, policy, second


def interact(request, hid, target, choose):
    start = request(dict(house=hid))
    responses = {}

    def check(code):
        answer = request(dict(code=code))
        responses[code] = answer
        return answer

    steps = policy.play(start["base"], dict(start["features"]), target, choose, check)
    return dict(
        house=hid,
        target=target,
        base=start["base"],
        answers=responses,
        steps=[step.code for step in steps],
        pick=steps[-1].pick,
        **steps[-1].value._asdict(),
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("houses", nargs="+")
    parser.add_argument("--switch", action="store_true")
    parser.add_argument("--target", type=int, choices=policy.TARGETS)
    args = parser.parse_args()
    torch.set_num_threads(1)
    choose = network.controller()
    if args.switch:
        choose = functools.partial(second.propose, first=choose)
    cmd = [shutil.which("node"), str(Path(__file__).with_suffix(".mjs"))]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as child:  # noqa: S603 - fixed worker

        def request(data):
            child.stdin.write(json.dumps(data) + "\n")
            child.stdin.flush()
            return json.loads(child.stdout.readline())

        try:
            for hid in args.houses:
                for t in (args.target,) if args.target else policy.TARGETS:
                    print(
                        json.dumps(interact(request, hid, t, choose), ensure_ascii=False),
                        flush=True,
                    )
        finally:
            child.stdin.close()
    if child.returncode:
        raise RuntimeError("Engine failed")


if __name__ == "__main__":
    main()
