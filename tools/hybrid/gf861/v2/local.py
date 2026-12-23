"""Локальный CPU-инференс Qwen3-4B-Instruct-2507 (INT8 + полный lm_head) для свободного JSON."""

import argparse
import gc
import json
import sys
import time

import torch
from torch import nn
from torch.ao.nn.quantized import dynamic

from tools.hybrid.gf6 import qwen

DEFAULT_MODEL_ID = qwen.DEFAULT_MODEL_ID
DEFAULT_THREADS = 2
DEFAULT_MAX_NEW_TOKENS = 600


def _quantize_full_lm_head(model: nn.Module) -> None:
    head = model.get_output_embeddings()
    if head is None:
        raise ValueError("Model has no output embeddings")
    if isinstance(head, dynamic.Linear):
        return
    if not isinstance(head, nn.Linear):
        raise TypeError(f"Expected nn.Linear output head, got {type(head).__name__}")
    # _quantize_linear copies weights into a fresh float32 Linear, leaving tied embed_tokens intact.
    q_head = qwen._quantize_linear(head, qwen._per_channel_qconfig())
    model.set_output_embeddings(q_head)


def _prepare_json_model(model: nn.Module, quantize: bool) -> nn.Module:
    model.eval()
    in_emb = model.get_input_embeddings()
    if in_emb is None:
        raise ValueError("Model has no input embeddings")
    in_emb.register_forward_hook(qwen._cast_embed_to_float32)
    if quantize:
        qwen._quantize_layers_inplace(model.base_model)
        _quantize_full_lm_head(model)
        gc.collect()
    return model


class QwenJsonGenerator:
    """Offline CPU-генерация свободного JSON локальной Qwen3-4B (INT8, полный lm_head)."""

    def __init__(
        self,
        threads: int = DEFAULT_THREADS,
        max_new_tokens: int = DEFAULT_MAX_NEW_TOKENS,
        model_id: str = DEFAULT_MODEL_ID,
        *,
        tokenizer=None,
        model: nn.Module | None = None,
        quantize: bool | None = None,
        use_chat_template: bool = True,
    ) -> None:
        if threads < 1:
            raise ValueError(f"threads must be >= 1, got {threads}")
        if max_new_tokens < 1:
            raise ValueError(f"max_new_tokens must be >= 1, got {max_new_tokens}")
        self.threads = int(threads)
        self.max_new_tokens = int(max_new_tokens)
        self.model_id = model_id
        self.use_chat_template = bool(use_chat_template)
        torch.set_num_threads(self.threads)
        if tokenizer is None or model is None:
            tokenizer, model = qwen._load_local_components(model_id)
            should_quantize = True if quantize is None else bool(quantize)
        else:
            tokenizer.padding_side = "left"
            should_quantize = bool(quantize) if quantize is not None else False
        self.tokenizer = tokenizer
        self.model = _prepare_json_model(model, quantize=should_quantize)

    def _format_prompt(self, prompt: str) -> str:
        if not isinstance(prompt, str):
            raise TypeError(f"Prompt must be str, got {type(prompt).__name__}")
        if not self.use_chat_template:
            return prompt
        messages = [{"role": "user", "content": prompt}]
        return self.tokenizer.apply_chat_template(
            messages,
            tokenize=False,
            add_generation_prompt=True,
        )

    def generate(self, prompt: str) -> dict[str, object]:
        torch.set_num_threads(self.threads)
        formatted = self._format_prompt(prompt)
        batch = self.tokenizer(formatted, return_tensors="pt")
        input_ids = batch["input_ids"]
        prompt_tokens = int(input_ids.shape[1])
        kwargs: dict[str, object] = {
            **batch,
            "max_new_tokens": self.max_new_tokens,
            "do_sample": False,
            "use_cache": True,
        }
        pad_id = getattr(self.tokenizer, "pad_token_id", None)
        if pad_id is not None:
            kwargs["pad_token_id"] = pad_id
        start = time.perf_counter()
        with torch.inference_mode():
            output_ids = self.model.generate(**kwargs)
        seconds = time.perf_counter() - start
        generated = output_ids[0, prompt_tokens:]
        text = self.tokenizer.decode(generated, skip_special_tokens=True)
        return {
            "text": text,
            "seconds": round(seconds, 6),
            "tokens": int(generated.shape[0]),
            "prompt_tokens": prompt_tokens,
            "model_id": self.model_id,
            "threads": self.threads,
            "max_new_tokens": self.max_new_tokens,
            "use_cache": True,
            "greedy": True,
        }


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Offline Qwen3-4B CPU JSON generator")
    parser.add_argument("--model-id", default=DEFAULT_MODEL_ID)
    parser.add_argument("--threads", type=int, default=DEFAULT_THREADS)
    parser.add_argument("--max-new-tokens", type=int, default=DEFAULT_MAX_NEW_TOKENS)
    parser.add_argument("--no-chat-template", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    prompt = sys.stdin.read()
    if not prompt.strip():
        raise ValueError("Empty prompt on stdin")
    generator = QwenJsonGenerator(
        threads=args.threads,
        max_new_tokens=args.max_new_tokens,
        model_id=args.model_id,
        use_chat_template=not args.no_chat_template,
    )
    result = generator.generate(prompt)
    sys.stdout.write(json.dumps(result, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
