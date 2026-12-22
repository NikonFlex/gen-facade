"""Синтетические тесты QwenPolicy (выбор 10 цифр, батч, порядок, левый паддинг)."""

from types import SimpleNamespace

import pytest
import torch
from torch import nn

from tools.hybrid.gf6.qwen import QwenPolicy, _quantize_layers_inplace

VOCAB_SIZE = 40
HIDDEN_SIZE = 16
PAD_ID = 0
DIGIT_OFFSET = 15


class _FakeTokenizer:
    def __init__(self) -> None:
        self.pad_token_id = PAD_ID
        self.eos_token_id = 1
        self.padding_side = "right"
        self.calls: list[tuple[list[dict], bool]] = []

    def encode(self, text: str, add_special_tokens: bool = False) -> list[int]:
        if len(text) == 1 and text.isdigit():
            return [DIGIT_OFFSET + int(text)]
        return [2 + (ord(ch) % 10) for ch in text]

    def apply_chat_template(
        self,
        messages: list[dict],
        tokenize: bool = False,
        add_generation_prompt: bool = True,
    ) -> str:
        self.calls.append((messages, add_generation_prompt))
        return f"<user>{messages[0]['content']}<assistant>"

    def __call__(self, texts: list[str], return_tensors: str = "pt", padding: bool = True) -> dict:
        seqs = [[2 + (ord(ch) % 10) for ch in t] for t in texts]
        max_len = max(len(s) for s in seqs)
        ids = []
        masks = []
        for seq in seqs:
            pad = max_len - len(seq)
            if self.padding_side == "left":
                ids.append([PAD_ID] * pad + seq)
                masks.append([0] * pad + [1] * len(seq))
            else:
                ids.append(seq + [PAD_ID] * pad)
                masks.append([1] * len(seq) + [0] * pad)
        return {
            "input_ids": torch.tensor(ids, dtype=torch.long),
            "attention_mask": torch.tensor(masks, dtype=torch.long),
        }


class _FakeBackbone(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.embed = nn.Embedding(VOCAB_SIZE, HIDDEN_SIZE, dtype=torch.bfloat16)
        self.proj = nn.Linear(HIDDEN_SIZE, HIDDEN_SIZE, bias=False, dtype=torch.bfloat16)
        self.norm = nn.LayerNorm(HIDDEN_SIZE, dtype=torch.bfloat16)

    def forward(self, input_ids: torch.Tensor, attention_mask: torch.Tensor) -> torch.Tensor:
        h = self.embed(input_ids)
        h = self.proj(h) * attention_mask.unsqueeze(-1).to(dtype=h.dtype)
        return self.norm(h)


class _FakeCausalLM(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.base_model = _FakeBackbone()
        self.lm_head = nn.Linear(HIDDEN_SIZE, VOCAB_SIZE, bias=False, dtype=torch.bfloat16)
        self.forward_calls = 0
        self.last_logits_to_keep = None

    def get_input_embeddings(self) -> nn.Module:
        return self.base_model.embed

    def get_output_embeddings(self) -> nn.Module:
        return self.lm_head

    def set_output_embeddings(self, new_head: nn.Module) -> None:
        self.lm_head = new_head

    def forward(
        self,
        input_ids: torch.Tensor,
        attention_mask: torch.Tensor,
        use_cache: bool = False,
        logits_to_keep: int = 0,
    ) -> SimpleNamespace:
        self.forward_calls += 1
        self.last_logits_to_keep = logits_to_keep
        hidden = self.base_model(input_ids, attention_mask)
        sliced = hidden[:, -logits_to_keep:, :] if logits_to_keep > 0 else hidden
        return SimpleNamespace(logits=self.lm_head(sliced))


def _make_policy(*, quantize: bool = True) -> tuple[QwenPolicy, _FakeTokenizer, _FakeCausalLM]:
    torch.manual_seed(782)
    tok = _FakeTokenizer()
    lm = _FakeCausalLM()
    if not quantize:
        lm.base_model.proj = lm.base_model.proj.to(dtype=torch.float32)
        lm.base_model.norm = lm.base_model.norm.to(dtype=torch.float32)
    policy = QwenPolicy(threads=2, tokenizer=tok, model=lm)
    if quantize:
        _quantize_layers_inplace(policy.model.base_model)
    return policy, tok, lm


def test_logits_single_forward_exact_ten_digits_and_batch_order():
    policy, tok, lm = _make_policy(quantize=False)
    prompts = ["short", "a much longer prompt with extra tokens"]
    batched = policy.logits(prompts)
    assert lm.forward_calls == 1
    assert lm.last_logits_to_keep == 1
    assert len(batched) == 2
    assert all(len(row) == 10 for row in batched)
    assert all(add_gen is True for _, add_gen in tok.calls)
    single_0 = policy.logits([prompts[0]])[0]
    single_1 = policy.logits([prompts[1]])[0]
    assert batched[0] == pytest.approx(single_0, abs=1e-5)
    assert batched[1] == pytest.approx(single_1, abs=1e-5)
    rev = policy.logits([prompts[1], prompts[0]])
    assert rev[0] == pytest.approx(batched[1], abs=1e-5)
    assert rev[1] == pytest.approx(batched[0], abs=1e-5)


def test_quantized_logits_batch_consistency():
    policy, _, lm = _make_policy(quantize=True)
    prompts = ["short", "a much longer prompt with extra tokens"]
    batched = policy.logits(prompts)
    assert lm.forward_calls == 1
    single_0 = policy.logits([prompts[0]])[0]
    single_1 = policy.logits([prompts[1]])[0]
    assert batched[0] == pytest.approx(single_0, abs=5e-2)
    assert batched[1] == pytest.approx(single_1, abs=5e-2)


def test_logits_empty_and_type_validation():
    policy, _, lm = _make_policy()
    assert policy.logits([]) == []
    assert lm.forward_calls == 0
    with pytest.raises(TypeError, match="Prompt must be str"):
        policy.logits([123])  # type: ignore[list-item]


def test_quantize_replaces_linear_and_keeps_embed_bf16():
    policy, _, _ = _make_policy()
    assert policy.model.base_model.embed.weight.dtype == torch.bfloat16
    assert policy.model.base_model.norm.weight.dtype == torch.float32
    assert not isinstance(policy.model.base_model.proj, nn.Linear)
    assert policy.model.lm_head.weight.shape == (10, HIDDEN_SIZE)
