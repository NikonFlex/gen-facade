"""Визуальная оценка соответствия фасада текстовому промпту (gf#400, gf#575).

Сравнивает 3 строки шага 1 (`stub`, `zero_shot`, `qlora`) на рендерах сгенерированных фасадов по:
1. Векторной метрике `prompt.score` (`genfacade/metrics/prompt.py`);
2. Растровому `CLIP-T` (`мультиязычный SigLIP 2`);
3. Растровому `VQAScore` (`P(Yes) / (P(Yes) + P(No))` через `Qwen/Qwen2.5-VL-3B-Instruct`,
   по протоколу Lin et al., ECCV 2024).

Дополнительно считает корреляцию Спирмена между векторным `prompt.score` и растровым `VQAScore`.
"""

import argparse
import gc
import json
import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from genfacade import config, edit
from genfacade.datasets.synthetic import build
from genfacade.metrics import prompt
from genfacade.models.step1_lora import DEFAULT_BASE_MODEL, Step1Predictor
from genfacade.models.step1_reference import DEFAULT_VLM_MODEL
from genfacade.models.step1_schema import extract_step1_state
from genfacade.render.preview import to_png
from genfacade.render.svg import sheet_svg
from genfacade.train import step1_corpus

DEFAULT_PROMPT_CLIP_MODEL = "google/siglip2-base-patch16-224"


@dataclass(frozen=True)
class PromptVisualRow:
    """Агрегированная строка сравнения одной модели шага 1."""

    model: str
    n: int
    vector_score: float
    clip_t: float
    vqa_score: float


def spearman_corr(xs: Sequence[float], ys: Sequence[float]) -> float | None:
    """Коэффициент ранговой корреляции Спирмена (без внешних зависимостей)."""
    n = len(xs)
    if n < 3 or len(ys) != n:
        return None
    rx = _ranks(xs)
    ry = _ranks(ys)
    mx = sum(rx) / n
    my = sum(ry) / n
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry, strict=True))
    den_x = math.sqrt(sum((a - mx) ** 2 for a in rx))
    den_y = math.sqrt(sum((b - my) ** 2 for b in ry))
    if den_x == 0 or den_y == 0:
        return None
    return round(num / (den_x * den_y), 4)


def _ranks(vals: Sequence[float]) -> list[float]:
    order = sorted(range(len(vals)), key=lambda i: vals[i])
    ranks = [0.0] * len(vals)
    i = 0
    while i < len(order):
        j = i + 1
        while j < len(order) and vals[order[j]] == vals[order[i]]:
            j += 1
        avg_rank = (i + j - 1) / 2.0 + 1.0
        for k in range(i, j):
            ranks[order[k]] = avg_rank
        i = j
    return ranks


def format_prompt_visual_table(
    rows: Sequence[PromptVisualRow], rho_vqa: float | None, rho_clip: float | None
) -> str:
    """Собрать Markdown-таблицу визуального соответствия промпту для ВКР."""
    lines = [
        "| Модель шага 1 | N | Vector prompt.score | CLIP-T | VQAScore (Qwen2.5-VL) |",
        "|---|---:|---:|---:|---:|",
    ]
    for r in rows:
        lines.append(
            f"| {r.model} | {r.n} | {r.vector_score:.3f} | {r.clip_t:.3f} | {r.vqa_score:.3f} |"
        )
    r_v = "—" if rho_vqa is None else f"{rho_vqa:.3f}"
    r_c = "—" if rho_clip is None else f"{rho_clip:.3f}"
    lines.append("")
    lines.append(
        f"**Согласие векторной метрики с растровыми (Spearman ρ):** "
        f"vs VQAScore = {r_v}, vs CLIP-T = {r_c}."
    )
    return "\n".join(lines)


def _open_rgb(path: Path) -> Any:
    from PIL import Image  # noqa: PLC0415

    with Image.open(path) as opened:
        return opened.convert("RGB")


def _free_cuda() -> None:
    import torch  # noqa: PLC0415

    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()


def _score_clip_text_pairs(
    pairs: Sequence[tuple[Path, str]], model_name: str = DEFAULT_PROMPT_CLIP_MODEL
) -> list[float]:
    import torch  # noqa: PLC0415
    from transformers import AutoModel, AutoProcessor  # noqa: PLC0415

    device = "cuda" if torch.cuda.is_available() else "cpu"
    processor = AutoProcessor.from_pretrained(model_name)
    model: Any = AutoModel.from_pretrained(model_name).to(device)
    model.eval()
    scores: list[float] = []
    for img_path, text in pairs:
        rgb = _open_rgb(img_path)
        inputs = processor(
            text=[text], images=rgb, return_tensors="pt", padding="max_length",
            max_length=model.config.text_config.max_position_embeddings, truncation=True
        ).to(device)
        with torch.no_grad():
            out = model(**inputs)
            img_f = out.image_embeds / out.image_embeds.norm(dim=-1, keepdim=True)
            txt_f = out.text_embeds / out.text_embeds.norm(dim=-1, keepdim=True)
            sim = float((img_f * txt_f).sum().item())
        scores.append(sim)  # Знак и ранги нужны для среднего и корреляции Спирмена.
    del model, processor
    _free_cuda()
    return scores


def _score_vqa_yes_no_pairs(
    pairs: Sequence[tuple[Path, str]], model_name: str = DEFAULT_VLM_MODEL
) -> list[float]:
    import torch  # noqa: PLC0415

    from genfacade.models.step1_reference import load_vlm_4bit  # noqa: PLC0415

    processor, model = load_vlm_4bit(model_name)
    device = next(model.parameters()).device

    yes_id = processor.tokenizer.encode("Yes", add_special_tokens=False)[0]
    no_id = processor.tokenizer.encode("No", add_special_tokens=False)[0]
    scores: list[float] = []
    for img_path, text in pairs:
        rgb = _open_rgb(img_path)
        question = (
            f'Does this architectural facade drawing match the description "{text}"? '
            "Answer with a single word: Yes or No."
        )
        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "image", "image": rgb},
                    {"type": "text", "text": question},
                ],
            }
        ]
        chat_text = processor.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )
        inputs = processor(text=[chat_text], images=[rgb], padding=True, return_tensors="pt")
        inputs = {k: v.to(device) for k, v in inputs.items()}
        with torch.no_grad():
            logits = model(**inputs).logits[0, -1]
            pair_logits = torch.stack([logits[yes_id], logits[no_id]]).float()
            prob_yes = float(torch.softmax(pair_logits, dim=0)[0].item())
        scores.append(round(prob_yes, 4))
    del model, processor
    _free_cuda()
    return scores


def _generate_model_renders(
    model_name: str,
    predictor: Step1Predictor | None,
    prompts: Sequence[str],
    out_dir: Path,
    cfg: config.Config,
) -> tuple[list[Path], list[float], list[int]]:
    invalid = []
    sub = out_dir / model_name
    sub.mkdir(parents=True, exist_ok=True)
    pngs: list[Path] = []
    vec_scores: list[float] = []
    for idx, text in enumerate(prompts):
        base_sheet = build.sample(idx, cfg).sheet
        state = extract_step1_state(base_sheet)
        resp = (
            edit.stub_edit(text, state, cfg)
            if predictor is None
            else predictor.predict(text, state, cfg)
        )
        if predictor is not None and predictor.invalid_json:
            invalid.append(idx)
        applied = edit.apply_edit(base_sheet, resp, cfg)
        report = prompt.evaluate(text, applied.sheet, cfg)
        vec_scores.append(round(report.score if report.score is not None else 0.0, 4))
        svg_path = sub / f"{idx:03d}.svg"
        png_path = sub / f"{idx:03d}.png"
        svg_path.write_text(sheet_svg(applied.sheet, cfg), encoding="utf-8")
        if not to_png(svg_path, png_path, 768):
            raise RuntimeError(f"Не собран растр {png_path}")
        pngs.append(png_path)
    return pngs, vec_scores, invalid


def run_eval(
    out_dir: Path,
    adapter_dir: Path,
    *,
    base_model: str = DEFAULT_BASE_MODEL,
    n_prompts: int = 30,
    clip_model: str = DEFAULT_PROMPT_CLIP_MODEL,
) -> int:
    cfg = config.load()
    out_dir.mkdir(parents=True, exist_ok=True)
    records = step1_corpus.build_records(n_prompts * 4, seed=101, prefix="vis", cfg=cfg)
    prompts = [r.prompt for r in records if r.mode == step1_corpus.ModeKind.CREATE][:n_prompts]

    model_specs: list[tuple[str, Step1Predictor | None]] = [
        ("stub", None),
        ("zero_shot", Step1Predictor(adapter_dir=None, base_model=base_model)),
        ("qlora", Step1Predictor(adapter_dir=adapter_dir, base_model=base_model)),
    ]

    all_pngs: dict[str, list[Path]] = {}
    all_vec: dict[str, list[float]] = {}
    invalid_json = {}
    for name, pred in model_specs:
        if pred is not None:
            pred.allow_base_only = pred.adapter_dir is None
            pred.fallback_to_stub = False
        pngs, vecs, invalid_json[name] = _generate_model_renders(name, pred, prompts, out_dir, cfg)
        all_pngs[name] = pngs
        all_vec[name] = vecs
        if pred is not None:
            pred.unload()

    flat_pairs = [
        (all_pngs[name][i], prompts[i])
        for name, _ in model_specs
        for i in range(len(prompts))
    ]
    flat_vec = [all_vec[name][i] for name, _ in model_specs for i in range(len(prompts))]
    flat_clip = _score_clip_text_pairs(flat_pairs, model_name=clip_model)
    flat_vqa = _score_vqa_yes_no_pairs(flat_pairs)

    rows: list[PromptVisualRow] = []
    n = len(prompts)
    for m_idx, (name, _) in enumerate(model_specs):
        lo, hi = m_idx * n, (m_idx + 1) * n
        rows.append(
            PromptVisualRow(
                model=name,
                n=n,
                vector_score=round(sum(flat_vec[lo:hi]) / n, 4),
                clip_t=round(sum(flat_clip[lo:hi]) / n, 4),
                vqa_score=round(sum(flat_vqa[lo:hi]) / n, 4),
            )
        )

    rho_vqa = spearman_corr(flat_vec, flat_vqa)
    rho_clip = spearman_corr(flat_vec, flat_clip)
    md = format_prompt_visual_table(rows, rho_vqa, rho_clip)
    (out_dir / "prompt_visual_summary.md").write_text(md + "\n", encoding="utf-8")
    (out_dir / "prompt_visual_details.json").write_text(
        json.dumps(
            {
                "rows": [r.__dict__ for r in rows],
                "spearman_vqa": rho_vqa,
                "spearman_clip": rho_clip,
                "clip_model": clip_model,
                "prompts": prompts,
                "invalid_json": invalid_json,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(md, flush=True)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    cli = argparse.ArgumentParser(description="Визуальная оценка соответствия фасада промпту.")
    cli.add_argument("--adapter", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--base-model", type=str, default=DEFAULT_BASE_MODEL)
    cli.add_argument("--n", type=int, default=30)
    cli.add_argument("--clip-model", default=DEFAULT_PROMPT_CLIP_MODEL)
    opts = cli.parse_args(argv)
    return run_eval(opts.out, opts.adapter, base_model=opts.base_model, n_prompts=opts.n,
                    clip_model=opts.clip_model)


if __name__ == "__main__":
    raise SystemExit(main())
