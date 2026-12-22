"""Локальный CPU-инференс Qwen3-4B-Instruct-2507 для логитов цифр 0..9 (gf#782)."""

import gc
import math

import torch
from torch import nn
from torch.ao import quantization
from torch.ao.nn.quantized import dynamic
from transformers import AutoModelForCausalLM, AutoTokenizer

DEFAULT_MODEL_ID = "Qwen/Qwen3-4B-Instruct-2507"
DIGITS = tuple(str(d) for d in range(10))


def _digit_token_ids(tokenizer) -> list[int]:
    ids = []
    for digit in DIGITS:
        encoded = tokenizer.encode(digit, add_special_tokens=False)
        if len(encoded) != 1:
            raise ValueError(f"Digit {digit!r} must map to a single token, got {encoded}")
        ids.append(int(encoded[0]))
    return ids


def _per_channel_qconfig() -> quantization.QConfig:
    return quantization.QConfig(
        activation=quantization.PlaceholderObserver.with_args(
            dtype=torch.quint8,
            is_dynamic=True,
        ),
        weight=quantization.PerChannelMinMaxObserver.with_args(
            dtype=torch.qint8,
            qscheme=torch.per_channel_symmetric,
        ),
    )


def _quantize_linear(module: nn.Linear, qconfig: quantization.QConfig) -> nn.Module:
    has_bias = module.bias is not None
    tmp = nn.Linear(module.in_features, module.out_features, bias=has_bias, dtype=torch.float32)
    with torch.no_grad():
        tmp.weight.copy_(module.weight.detach().to(dtype=torch.float32))
        if has_bias:
            tmp.bias.copy_(module.bias.detach().to(dtype=torch.float32))
    tmp.qconfig = qconfig
    q_mod = dynamic.Linear.from_float(tmp)
    del tmp
    return q_mod


def _quantize_layers_inplace(backbone: nn.Module) -> None:
    qconfig = _per_channel_qconfig()
    for name, child in list(backbone.named_children()):
        if isinstance(child, nn.Embedding):
            continue
        if isinstance(child, nn.Linear):
            q_child = _quantize_linear(child, qconfig)
            setattr(backbone, name, q_child)
            del child
        elif len(list(child.children())) > 0:
            _quantize_layers_inplace(child)
        else:
            child.to(dtype=torch.float32)


def _cast_embed_to_float32(
    _module: nn.Module,
    _inputs: tuple,
    output: torch.Tensor,
) -> torch.Tensor:
    return output.to(dtype=torch.float32)


def _install_digit_head(model: nn.Module, digit_ids: list[int]) -> None:
    out_emb = model.get_output_embeddings()
    if out_emb is None:
        raise ValueError("Model has no output embeddings")
    weight = out_emb.weight.detach()[digit_ids].to(dtype=torch.float32).clone()
    head = nn.Linear(weight.shape[1], len(digit_ids), bias=False, dtype=torch.float32)
    with torch.no_grad():
        head.weight.copy_(weight)
    model.set_output_embeddings(head)


def _prepare_model(model: nn.Module, digit_ids: list[int], quantize: bool) -> nn.Module:
    model.eval()
    _install_digit_head(model, digit_ids)
    backbone = model.base_model
    in_emb = model.get_input_embeddings()
    if in_emb is None:
        raise ValueError("Model has no input embeddings")
    in_emb.register_forward_hook(_cast_embed_to_float32)
    if quantize:
        _quantize_layers_inplace(backbone)
        gc.collect()
    return model


def _load_local_components(model_id: str) -> tuple[object, nn.Module]:
    tokenizer = AutoTokenizer.from_pretrained(model_id, local_files_only=True)
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "left"
    model = AutoModelForCausalLM.from_pretrained(
        model_id,
        dtype=torch.bfloat16,
        low_cpu_mem_usage=True,
        local_files_only=True,
    )
    return tokenizer, model


class QwenPolicy:
    """CPU-инференс локальной Qwen3-4B: логиты 10 цифр 0..9 за один forward."""

    def __init__(
        self,
        threads: int = 3,
        model_id: str = DEFAULT_MODEL_ID,
        *,
        tokenizer=None,
        model: nn.Module | None = None,
    ) -> None:
        if threads < 1:
            raise ValueError(f"threads must be >= 1, got {threads}")
        self.threads = int(threads)
        torch.set_num_threads(self.threads)
        if tokenizer is None or model is None:
            tokenizer, model = _load_local_components(model_id)
            quantize = True
        else:
            tokenizer.padding_side = "left"
            quantize = False
        self.tokenizer = tokenizer
        self.digit_ids = _digit_token_ids(self.tokenizer)
        self.model = _prepare_model(model, self.digit_ids, quantize=quantize)

    def _format_prompts(self, prompts: list[str]) -> list[str]:
        rendered = []
        for prompt in prompts:
            if not isinstance(prompt, str):
                raise TypeError(f"Prompt must be str, got {type(prompt).__name__}")
            messages = [{"role": "user", "content": prompt}]
            text = self.tokenizer.apply_chat_template(
                messages,
                tokenize=False,
                add_generation_prompt=True,
            )
            rendered.append(text)
        return rendered

    def logits(self, prompts: list[str]) -> list[list[float]]:
        """Возвращает сырые логиты последнего токена для цифр 0..9 по порядку prompts."""
        if not prompts:
            return []
        torch.set_num_threads(self.threads)
        texts = self._format_prompts(prompts)
        batch = self.tokenizer(texts, return_tensors="pt", padding=True)
        with torch.inference_mode():
            out = self.model(
                input_ids=batch["input_ids"],
                attention_mask=batch["attention_mask"],
                use_cache=False,
                logits_to_keep=1,
            )
            last = out.logits[:, -1, :].to(dtype=torch.float32).cpu()
        rows = last.tolist()
        for row in rows:
            if len(row) != len(DIGITS) or not all(math.isfinite(v) for v in row):
                raise ValueError("Invalid or non-finite digit logits")
        return rows
