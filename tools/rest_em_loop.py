"""Многораундовый прогон ReST-EM на Split.TRAIN источника manual + realtest (gf#617)."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

from genfacade.schema import Split


def copy_val_split(src_manual: Path, dst_manual: Path) -> int:
    """Копирует в папку раунда ReST-EM только дома Split.VAL (никогда TRAIN и никогда TEST)."""
    copied = 0
    for path in sorted(src_manual.glob("*.json")):
        if path.name.startswith("_"):
            continue
        meta = json.loads(path.read_text(encoding="utf-8"))
        if meta.get("split") == Split.VAL.value:
            shutil.copy2(path, dst_manual / path.name)
            copied += 1
    if copied == 0:
        raise ValueError(f"В {src_manual} не найдено ни одного дома Split.VAL")
    return copied


def train_toml(init: Path, *, epochs: int, lr: str, mix: int) -> str:
    """Собрать train.toml для одного раунда дообучения ReST-EM."""
    lines = [
        "[fit]",
        f"epochs = {epochs}",
        f"lr = {lr}",
        "warmup_steps = 20",
        "save_every = 1",
        f'init = "{init}"',
        "skip_longer = true",
    ]
    if mix > 0:
        lines += ["", "[fit.mix]", f"synthetic = {mix}"]
    lines += ["", "[probe]", "every = 1", ""]
    return "\n".join(lines)


def _run(cmd: list[str]) -> None:
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)  # noqa: S603


def _write_data_cfg(folder: Path, samples_dir: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "data.toml").write_text(
        f'[paths]\nsamples_dir = "{samples_dir}"\n',
        encoding="utf-8",
    )
    return folder


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--init", type=Path, required=True)
    parser.add_argument("--samples", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--rounds", type=int, default=2)
    parser.add_argument("--ft-epochs", type=int, default=3)
    parser.add_argument("--lr", default="5e-5")
    parser.add_argument("--mix", type=int, default=1500)
    parser.add_argument("--keep-share", type=float, default=0.5)
    parser.add_argument("--samples-per-house", type=int, default=8)
    parser.add_argument("--fast", action="store_true")
    args = parser.parse_args(argv)

    out = args.out.resolve()
    samples = args.samples.resolve()
    init_model = args.init.resolve()
    out.mkdir(parents=True, exist_ok=True)

    src_cfg = _write_data_cfg(out / "cfg-src", samples)
    _run(["genfacade", "-c", str(src_cfg), "manual"])
    if args.mix > 0 and not (samples / "synthetic" / "_tokens.npz").is_file():
        _run(["genfacade", "-c", str(src_cfg), "tokens"])

    cur_model = init_model
    models = [f"base={init_model}"]
    for r in range(1, args.rounds + 1):
        print(f"=== ReST-EM round {r}/{args.rounds} ===", flush=True)
        r_dir = out / f"round-{r}"
        r_samples = r_dir / "samples"
        _run([
            "genfacade", "-c", str(src_cfg), "rest-em",
            "--source", "manual",
            "--ref-source", "manual",
            "--out", str(r_samples),
            "--keep-share", str(args.keep_share),
            "--samples-per-house", str(args.samples_per_house),
            "--checkpoint", str(cur_model),
        ])
        copied = copy_val_split(samples / "manual", r_samples / "manual")
        print(f"round {r}: copied {copied} Split.VAL houses", flush=True)
        if args.mix > 0:
            syn_link = r_samples / "synthetic"
            if syn_link.is_symlink() or syn_link.exists():
                syn_link.unlink()
            syn_link.symlink_to(samples / "synthetic")

        r_cfg = _write_data_cfg(r_dir / "cfg", r_samples)
        _run(["genfacade", "-c", str(r_cfg), "tokens", "-s", "manual"])
        (r_cfg / "train.toml").write_text(
            train_toml(cur_model, epochs=args.ft_epochs, lr=args.lr, mix=args.mix),
            encoding="utf-8",
        )
        fit_dir = r_dir / "fit"
        _run(["genfacade", "-c", str(r_cfg), "train", "-s", "manual", "-o", str(fit_dir)])
        cur_model = fit_dir / "model.pt"
        shutil.copy2(cur_model, out / "latest.pt")
        models.append(f"rest-r{r}={cur_model}")

    realtest_cmd = ["genfacade", "-c", str(src_cfg), "realtest"]
    if args.fast:
        realtest_cmd.append("--fast")
    for m in models:
        realtest_cmd += ["--model", m]
    realtest_cmd += ["-o", str(out / "realtest")]
    _run(realtest_cmd)
    summary = out / "realtest" / "summary.md"
    if summary.is_file():
        print(summary.read_text(encoding="utf-8"), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
