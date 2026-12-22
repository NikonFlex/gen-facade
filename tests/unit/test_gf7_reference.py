"""Unit tests for GF7 streaming-FP32 reference Qwen policy and CLI."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import torch
from torch import nn

from tools.hybrid.gf7 import policy, reference


class TinyCausalLM(nn.Module):
    """Minimal CausalLM matching the hooks used by gf6.qwen."""

    def __init__(self, vocab: int = 32, dim: int = 8) -> None:
        super().__init__()
        self.embed = nn.Embedding(vocab, dim)
        self.proj = nn.Linear(dim, dim, bias=True)
        self.norm = nn.LayerNorm(dim)
        self.lm_head = nn.Linear(dim, vocab, bias=False)

    @property
    def base_model(self) -> nn.Module:
        return self

    def get_input_embeddings(self) -> nn.Embedding:
        return self.embed

    def get_output_embeddings(self) -> nn.Linear:
        return self.lm_head

    def set_output_embeddings(self, head: nn.Module) -> None:
        self.lm_head = head

    def forward(
        self,
        input_ids: torch.Tensor,
        attention_mask: torch.Tensor | None = None,
        use_cache: bool = False,
        logits_to_keep: int = 1,
    ) -> SimpleNamespace:
        del attention_mask, use_cache
        h = self.embed(input_ids)
        h = self.norm(torch.tanh(self.proj(h)))
        h = h[:, -logits_to_keep:, :]
        return SimpleNamespace(logits=self.lm_head(h))


class FakeTokenizer:
    padding_side = "left"

    def encode(self, text: str, add_special_tokens: bool = False) -> list[int]:
        del add_special_tokens
        return [int(text) + 1]

    def apply_chat_template(
        self,
        messages: list[dict],
        tokenize: bool = False,
        add_generation_prompt: bool = True,
    ) -> str:
        del tokenize, add_generation_prompt
        return messages[0]["content"]

    def __call__(self, texts: list[str], return_tensors: str = "pt", padding: bool = True) -> dict:
        del return_tensors, padding
        ids = [[(ord(ch) % 20) + 1 for ch in text[:16]] for text in texts]
        tensor = torch.tensor(ids, dtype=torch.long)
        return {"input_ids": tensor, "attention_mask": torch.ones_like(tensor)}


def test_streaming_fp32_matches_full_fp32_bf16_weights() -> None:
    torch.manual_seed(42)
    digit_ids = [i + 1 for i in range(10)]
    bf16_model = TinyCausalLM().to(dtype=torch.bfloat16)

    # Full FP32 reference from the exact same bfloat16 weights.
    fp32_model = TinyCausalLM().to(dtype=torch.float32)
    fp32_model.load_state_dict({k: v.float() for k, v in bf16_model.state_dict().items()})
    fp32_head = nn.Linear(8, 10, bias=False, dtype=torch.float32)
    with torch.no_grad():
        fp32_head.weight.copy_(fp32_model.lm_head.weight[digit_ids])
    fp32_model.set_output_embeddings(fp32_head)
    fp32_model.eval()

    ref_policy = reference.ReferenceQwenPolicy(
        threads=1,
        tokenizer=FakeTokenizer(),
        model=bf16_model,
    )
    # Weights inside linear backbone remain bfloat16 (no FP32 duplication).
    assert isinstance(ref_policy.model.proj, reference.StreamingFP32Linear)
    assert ref_policy.model.proj.weight.dtype is torch.bfloat16
    assert ref_policy.model.norm.weight.dtype is torch.float32

    tok = FakeTokenizer()
    batch = tok(["Привет мир"], return_tensors="pt", padding=True)
    with torch.inference_mode():
        expected = fp32_model(**batch).logits[:, -1, :].tolist()[0]
    actual = ref_policy.logits(["Привет мир"])[0]
    assert len(actual) == 10
    assert actual == pytest.approx(expected, abs=1e-5)


def test_first_only_limit_and_resume_into_full_run(tmp_path: Path) -> None:
    jobs_path = tmp_path / "jobs.json"
    rows_dir = tmp_path / "rows"
    first_dir = tmp_path / "first"
    out_dir = tmp_path / "choices"
    rows_dir.mkdir()
    row = {
        "id": "h01",
        "base": {"project": {}, "result": {"living": 100.0, "privateRays": 4, "garden": 2.0}},
        "trials": [
            {
                "id": i,
                "label": f"t{i}",
                "ok": True,
                "result": {"living": 120.0, "privateRays": 4, "garden": 3.0},
                "project": {},
            }
            for i in range(9)
        ],
    }
    (rows_dir / "h01.json").write_text(json.dumps(row), encoding="utf-8")
    jobs = [
        {"id": "j01", "house": "h01", "text": "Хочу больше света в гостиной."},
        {"id": "j02", "house": "h01", "text": "Важна приватность спальни."},
    ]
    jobs_path.write_text(json.dumps(jobs, ensure_ascii=False), encoding="utf-8")

    class ScriptedPolicy:
        def __init__(self) -> None:
            self.calls: list[str] = []

        def logits(self, prompts: list[str]) -> list[list[float]]:
            assert len(prompts) == 1
            self.calls.append(prompts[0])
            row_l = [-1.0] * 10
            row_l[1] = 5.0
            return [row_l]

    p_first = ScriptedPolicy()
    paths = reference.ReferencePaths(
        jobs=jobs_path, rows=rows_dir, out=out_dir, first_dir=first_dir
    )
    assert reference.run_first_only(paths, p_first, limit=1) == 1
    assert len(p_first.calls) == 1
    assert (first_dir / "j01.json").is_file()
    assert not (first_dir / "j02.json").exists()
    cached = json.loads((first_dir / "j01.json").read_text(encoding="utf-8"))
    assert cached["id"] == "j01" and cached["goal"] == 0
    assert cached["prompt"] == policy.first_prompt(jobs[0]["text"])
    assert len(cached["logits"]) == 10 and cached["seconds"] >= 0.0

    # Full run with limit=1 must reuse cached first prompt without re-calling model for step 1.
    p_full = ScriptedPolicy()
    assert reference.run_with_cache(paths, p_full, limit=1) == 1
    assert len(p_full.calls) == 1
    saved = json.loads((out_dir / "j01.json").read_text(encoding="utf-8"))
    assert saved["goal"] == 0 and saved["second"] == 0

    # Mismatched cached prompt must fail loudly.
    cached["prompt"] = "чужой запрос"
    (first_dir / "j01.json").write_text(json.dumps(cached, ensure_ascii=False), encoding="utf-8")
    (out_dir / "j01.json").unlink()
    with pytest.raises(ValueError, match="prompt mismatch"):
        reference.run_with_cache(paths, ScriptedPolicy(), limit=1)
