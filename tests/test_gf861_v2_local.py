"""Тесты на заглушке для offline CLI tools/hybrid/gf861/v2/local.py."""

import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from unittest import mock

import torch
from torch import nn
from torch.ao.nn.quantized import dynamic

from tools.hybrid.gf861.v2 import local


class _StubTokenizer:
    def __init__(self) -> None:
        self.pad_token_id = 0
        self.eos_token_id = 2
        self.eos_token = "<eos>"  # noqa: S105
        self.padding_side = "right"
        self.last_prompt: str | None = None
        self.chat_called = False

    def apply_chat_template(self, messages, tokenize=False, add_generation_prompt=True):
        self.chat_called = True
        assert tokenize is False
        assert add_generation_prompt is True
        return f"<user>{messages[0]['content']}</user><assistant>"

    def __call__(self, text, return_tensors="pt"):
        self.last_prompt = text
        ids = torch.tensor([[10, 11, 12]], dtype=torch.long)
        mask = torch.ones_like(ids)
        return {"input_ids": ids, "attention_mask": mask}

    def decode(self, ids, skip_special_tokens=True):
        assert skip_special_tokens is True
        return json.dumps({"ok": True, "tokens": [int(x) for x in ids]})


class _StubCausalModel(nn.Module):
    def __init__(self, hidden: int = 8, vocab: int = 16) -> None:
        super().__init__()
        self.embed = nn.Embedding(vocab, hidden, dtype=torch.bfloat16)
        self.proj = nn.Linear(hidden, hidden, bias=False, dtype=torch.bfloat16)
        self.lm_head = nn.Linear(hidden, vocab, bias=False, dtype=torch.bfloat16)
        self.base_model = nn.Module()
        self.base_model.embed = self.embed
        self.base_model.proj = self.proj
        self.generate_kwargs: dict | None = None

    def get_input_embeddings(self):
        return self.embed

    def get_output_embeddings(self):
        return self.lm_head

    def set_output_embeddings(self, new_head):
        self.lm_head = new_head

    def generate(self, **kwargs):
        self.generate_kwargs = kwargs
        prefix = kwargs["input_ids"]
        extra = torch.tensor([[13, 14, 15]], dtype=torch.long)
        return torch.cat([prefix, extra], dim=1)


class LocalGeneratorTests(unittest.TestCase):
    def test_generate_uses_greedy_cache_two_threads_and_600_tokens(self) -> None:
        tok = _StubTokenizer()
        model = _StubCausalModel()
        gen = local.QwenJsonGenerator(tokenizer=tok, model=model)
        self.assertEqual(gen.threads, 2)
        self.assertEqual(gen.max_new_tokens, 600)

        out = gen.generate("raw prompt text")
        self.assertTrue(tok.chat_called)
        self.assertEqual(out["tokens"], 3)
        self.assertEqual(out["prompt_tokens"], 3)
        self.assertEqual(out["threads"], 2)
        self.assertEqual(out["max_new_tokens"], 600)
        self.assertTrue(out["use_cache"])
        self.assertTrue(out["greedy"])
        self.assertIsInstance(out["seconds"], float)
        self.assertGreaterEqual(out["seconds"], 0.0)
        self.assertEqual(json.loads(out["text"]), {"ok": True, "tokens": [13, 14, 15]})

        kwargs = model.generate_kwargs
        self.assertIsNotNone(kwargs)
        self.assertFalse(kwargs["do_sample"])
        self.assertTrue(kwargs["use_cache"])
        self.assertEqual(kwargs["max_new_tokens"], 600)

    def test_quantize_keeps_full_lm_head_and_quantizes_it_int8(self) -> None:
        tok = _StubTokenizer()
        model = _StubCausalModel(hidden=8, vocab=16)
        gen = local.QwenJsonGenerator(tokenizer=tok, model=model, quantize=True)
        head = gen.model.get_output_embeddings()
        self.assertIsInstance(head, dynamic.Linear)
        self.assertEqual(head.in_features, 8)
        self.assertEqual(head.out_features, 16)
        self.assertIsInstance(gen.model.base_model.proj, dynamic.Linear)
        self.assertIsInstance(gen.model.get_input_embeddings(), nn.Embedding)

    def test_cli_reads_stdin_and_prints_json_only(self) -> None:
        tok = _StubTokenizer()
        model = _StubCausalModel()
        buf = io.StringIO()
        with (
            mock.patch.object(local.qwen, "_load_local_components", return_value=(tok, model)),
            mock.patch.object(sys, "stdin", io.StringIO("Сгенерируй концепт дома")),
            redirect_stdout(buf),
        ):
            code = local.main(["--max-new-tokens", "600", "--threads", "2"])
        self.assertEqual(code, 0)
        payload = json.loads(buf.getvalue().strip())
        self.assertEqual(payload["tokens"], 3)
        self.assertEqual(payload["threads"], 2)
        self.assertEqual(payload["max_new_tokens"], 600)
        self.assertIn("text", payload)
        self.assertIn("seconds", payload)
        self.assertIn("Сгенерируй концепт дома", tok.last_prompt)

    def test_cli_rejects_empty_stdin(self) -> None:
        with mock.patch.object(sys, "stdin", io.StringIO("   \n")):
            with self.assertRaises(ValueError):
                local.main([])


if __name__ == "__main__":
    unittest.main()
