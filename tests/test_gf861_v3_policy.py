"""Тесты Graph2DSL v0.3 на синтетическом корпусе (без test-данных)."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import torch

from tools.hybrid.gf861.v3 import policy, policy_dsl, policy_graph, policy_model

SAMPLE_GRAPH = {
    "outline": "bar",
    "floors": 1,
    "azimuth": 0,
    "rooms": [
        {
            "id": "1-1",
            "floor": 1,
            "type": "storage",
            "area": 8.0,
            "center": [5.0, 2.0],
            "box": [4.0, 0.0, 6.0, 4.0],
            "walls": [
                {
                    "wall": 0,
                    "from": 4.0,
                    "to": 6.0,
                    "length": 2.0,
                    "orientation": "street",
                    "neighbours": [],
                    "windows": [],
                }
            ],
        },
        {
            "id": "1-2",
            "floor": 1,
            "type": "living",
            "area": 24.0,
            "center": [3.0, 7.0],
            "box": [0.0, 4.0, 6.0, 8.0],
            "walls": [
                {
                    "wall": 2,
                    "from": 0.0,
                    "to": 6.0,
                    "length": 6.0,
                    "orientation": "garden",
                    "neighbours": ["B"],
                    "windows": [{"ordinal": 0, "u": 3.0, "width": 2.0, "b": 0.3, "t": 2.3}],
                },
                {
                    "wall": 3,
                    "from": 4.0,
                    "to": 8.0,
                    "length": 4.0,
                    "orientation": "side",
                    "neighbours": [],
                    "windows": [{"ordinal": 0, "u": 6.0, "width": 1.6, "b": 0.3, "t": 2.3}],
                },
            ],
        },
        {
            "id": "1-3",
            "floor": 1,
            "type": "bedroom",
            "area": 18.0,
            "center": [8.0, 2.0],
            "box": [6.0, 0.0, 10.0, 4.0],
            "walls": [
                {
                    "wall": 0,
                    "from": 6.0,
                    "to": 10.0,
                    "length": 4.0,
                    "orientation": "street",
                    "neighbours": [],
                    "windows": [{"ordinal": 0, "u": 8.0, "width": 1.4, "b": 0.95, "t": 2.3}],
                },
                {
                    "wall": 1,
                    "from": 0.0,
                    "to": 4.0,
                    "length": 4.0,
                    "orientation": "side",
                    "neighbours": ["C"],
                    "windows": [{"ordinal": 0, "u": 2.0, "width": 1.4, "b": 0.95, "t": 2.3}],
                },
            ],
        },
        {
            "id": "1-4",
            "floor": 1,
            "type": "kitchen",
            "area": 16.0,
            "center": [8.0, 6.0],
            "box": [6.0, 4.0, 10.0, 8.0],
            "walls": [
                {
                    "wall": 1,
                    "from": 4.0,
                    "to": 8.0,
                    "length": 4.0,
                    "orientation": "side",
                    "neighbours": ["C"],
                    "windows": [{"ordinal": 0, "u": 6.0, "width": 1.2, "b": 0.95, "t": 2.3}],
                },
                {
                    "wall": 2,
                    "from": 6.0,
                    "to": 10.0,
                    "length": 4.0,
                    "orientation": "garden",
                    "neighbours": ["B"],
                    "windows": [],
                },
            ],
        },
        {
            "id": "1-5",
            "floor": 1,
            "type": "bath",
            "area": 6.0,
            "center": [5.0, 5.0],
            "box": [4.0, 4.0, 6.0, 6.0],
            "walls": [],
        },
    ],
    "walls": [
        {
            "wall": 0,
            "length": 10.0,
            "start": [0.0, 0.0],
            "end": [10.0, 0.0],
            "orientation": "street",
            "neighbours": [],
        },
        {
            "wall": 1,
            "length": 8.0,
            "start": [10.0, 0.0],
            "end": [10.0, 8.0],
            "orientation": "side",
            "neighbours": ["C"],
        },
        {
            "wall": 2,
            "length": 10.0,
            "start": [10.0, 8.0],
            "end": [0.0, 8.0],
            "orientation": "garden",
            "neighbours": ["B"],
        },
        {
            "wall": 3,
            "length": 8.0,
            "start": [0.0, 8.0],
            "end": [0.0, 0.0],
            "orientation": "side",
            "neighbours": [],
        },
    ],
    "neighbours": [
        {"id": "B", "bounds": [0, 18, 10, 24], "top": 5},
        {"id": "C", "bounds": [18, 0, 24, 8], "top": 4},
    ],
    "doors": [
        [{"u": 5.0, "width": 0.9, "b": 0.0, "t": 2.4, "panes": 1, "kind": "entry"}],
        [],
        [],
        [],
    ],
    "baseline": {
        "calls": 1,
        "settings": {"composition": "balanced", "rhythm": "regular", "order": "observe"},
        "reason": "",
    },
}


def _make_sample_dsl(niche: int) -> dict:
    comp, rhythm, order = policy_dsl.NICHE_PRESETS[niche]
    roof = "gable" if niche % 4 == 2 else ("flat" if niche % 4 == 0 else "shed")
    if roof != "gable" and order == "gable":
        order = "observe"
    finish = "base" if niche % 2 == 0 else "entry"
    material = "plaster" if niche % 3 == 0 else ("concrete" if niche % 3 == 1 else "stone")
    templates = policy_dsl.DEFAULT_DECOR_TEMPLATES
    decor = list(templates[niche % len(templates)])
    ops = []
    if niche % 3 == 0:
        ops = [{"room": "1-2", "floor": 1, "wall": 2, "ordinal": 0, "op": "shift", "dx": -0.4}]
    elif niche % 3 == 1:
        ops = [{"room": "1-3", "floor": 1, "wall": 1, "ordinal": 0, "op": "remove"}]
    bands = (
        []
        if finish == "base"
        else [
            {
                "wall": 1,
                "from": 0.0,
                "to": 0.5,
                "bottom": 0.2,
                "top": 0.65,
                "role": "accent",
                "material": "wood",
            }
        ]
    )
    return {
        "style": 1 + (niche * 2) % 24,
        "roof": roof,
        "material": material,
        "secondary": "wood",
        "finish": finish,
        "bands": bands,
        "decor": decor,
        "composition": comp,
        "rhythm": rhythm,
        "profile": ["wide", "tall", "narrow", "band"][niche % 4],
        "order": order,
        "ops": ops,
    }


def _write_synthetic_train(train_dir: Path) -> None:
    train_dir.mkdir(parents=True, exist_ok=True)
    for h_idx in range(3):
        rows = []
        for niche in range(9):
            intent = [0.0] * 7
            intent[niche % 4] = 1.0
            if intent[2] == 1.0:
                intent[4] = 1.0
                intent[5] = 1.0
            if intent[3] == 1.0:
                intent[6] = 1.0
            rows.append(
                {
                    "dsl": _make_sample_dsl(niche),
                    "niche": niche,
                    "intent": intent,
                    "ok": True,
                    "eligible": True,
                    "score": 1.0 if niche % 2 == 0 else 0.75,
                    "full": niche % 2 == 0,
                    "light": 260.0,
                    "privacy": 15.0,
                }
            )
        rows.append(
            {
                "dsl": _make_sample_dsl(0),
                "niche": 0,
                "intent": [1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
                "ok": False,
                "eligible": False,
                "score": 0.0,
                "full": False,
                "light": None,
                "privacy": None,
            }
        )
        payload = {"id": f"syn-{h_idx}", "graph": SAMPLE_GRAPH, "rows": rows}
        (train_dir / f"syn-{h_idx}.json").write_text(json.dumps(payload), encoding="utf-8")


class Graph2DslPolicyTests(unittest.TestCase):
    def test_param_count_in_target_range(self) -> None:
        vocab = policy_dsl.Vocab.from_defaults()
        model = policy_model.Graph2DSL(vocab)
        n_params = sum(p.numel() for p in model.parameters())
        self.assertGreaterEqual(n_params, 800_000, f"Too few params: {n_params}")
        self.assertLessEqual(n_params, 1_600_000, f"Too many params: {n_params}")

    def test_exact_niches_and_default_templates(self) -> None:
        self.assertEqual(len(policy_dsl.NICHE_PRESETS), 9)
        self.assertEqual(policy_dsl.NICHE_PRESETS[0], ("balanced", "regular", "observe"))
        self.assertEqual(policy_dsl.NICHE_PRESETS[4], ("open", "paired", "entry"))
        self.assertEqual(policy_dsl.NICHE_PRESETS[8], ("quiet", "regular", "entry"))
        self.assertEqual(
            policy_dsl.DEFAULT_DECOR_TEMPLATES,
            ((), (5, 11), (5, 109), (98,), (132,), (36, 98), (110, 140), (41, 42)),
        )
        vocab = policy_dsl.Vocab.from_defaults()
        self.assertFalse(policy_dsl.mask_band_template(vocab, SAMPLE_GRAPH, "base")[1])
        self.assertTrue(policy_dsl.mask_band_template(vocab, SAMPLE_GRAPH, "entry")[1])

    def test_graph_features_include_internal_rooms_and_relations(self) -> None:
        enc = policy_graph.encode_graph(SAMPLE_GRAPH)
        self.assertEqual(enc["room_feats"].shape[0], 5)
        self.assertEqual(enc["rel_bias"].shape[:2], (5, 5))
        self.assertEqual(enc["global_feats"].shape[0], policy_graph.GLOBAL_FEAT_DIM)
        self.assertEqual(len(enc["windows"]), 5)

    def test_masks_block_invalid_order_wings_and_banned_decor(self) -> None:
        vocab = policy_dsl.Vocab.from_defaults()
        order_mask_flat = policy_dsl.mask_order(vocab, "flat")
        self.assertFalse(order_mask_flat[vocab.orders.index("gable")])
        order_mask_gable = policy_dsl.mask_order(vocab, "gable")
        self.assertTrue(order_mask_gable[vocab.orders.index("gable")])
        finish_mask = policy_dsl.mask_finish(vocab, SAMPLE_GRAPH)
        self.assertFalse(finish_mask[vocab.finishes.index("wings")])
        for tmpl in vocab.decor_templates:
            for banned in policy_dsl.BANNED_DECOR:
                self.assertNotIn(banned, tmpl)

    def test_ops_state_masks_respect_room_count_and_geometry(self) -> None:
        state = policy_dsl.OpState.from_graph(SAMPLE_GRAPH)
        candidates = state.candidates()
        self.assertEqual([c for c in candidates if c.room == "1-4" and c.op == "remove"], [])
        r12_remove = [c for c in candidates if c.room == "1-2" and c.op == "remove"]
        self.assertGreaterEqual(len(r12_remove), 1)
        state.apply(r12_remove[0])
        rem = [c for c in state.candidates() if c.room == "1-2" and c.op == "remove"]
        self.assertEqual(rem, [])

    def test_vectorized_train_smoke_and_batched_36_dsls(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            train_dir = root / "train"
            ckpt = root / "models" / "policy.pt"
            stats_path = root / "models" / "policy.stats.json"
            _write_synthetic_train(train_dir)

            rc = policy.main(
                [
                    "--train-dir",
                    str(train_dir),
                    "--out",
                    str(ckpt),
                    "--stats",
                    str(stats_path),
                    "--epochs",
                    "2",
                    "--batch-size",
                    "64",
                    "--seed",
                    "123",
                    "--threads",
                    "1",
                ]
            )
            self.assertEqual(rc, 0)
            stats = json.loads(stats_path.read_text(encoding="utf-8"))
            self.assertEqual(stats["seed"], 123)
            self.assertEqual(stats["batch_size"], 64)
            self.assertEqual(len(stats["losses"]), 2)
            self.assertIn("seconds_per_epoch", stats)

            torch.set_num_threads(1)
            fn = policy.load_policy(ckpt)
            intent = [0.0, 0.0, 1.0, 0.0, 1.0, 1.0, 0.0]
            out_a = fn(SAMPLE_GRAPH, intent, 7)
            out_b = fn(SAMPLE_GRAPH, intent, 7)
            self.assertEqual(len(out_a), 36)
            self.assertEqual(out_a, out_b)
            self.assertEqual(len({json.dumps(p, sort_keys=True) for p in out_a}), 36)

            for p in out_a:
                self.assertEqual(list(p.keys()), policy_dsl.DSL_FIELDS)
                policy_dsl.validate_dsl(p, SAMPLE_GRAPH)
                self.assertTrue(all(code not in (5, 6, 7, 89) for code in p["decor"]))
                self.assertIn(p["material"], policy_dsl.MODERN_MATERIALS)
                self.assertIn(p["roof"], ("flat", "shed"))

            node_bin = shutil.which("node")
            self.assertIsNotNone(node_bin)
            js_code = (
                "import {expand} from './tools/hybrid/gf861/v2/dsl.mjs';"
                "import fs from 'node:fs';"
                "const d=JSON.parse(fs.readFileSync(0,'utf8'));"
                "const house={id:'syn',outline:'bar',project:{input:{"
                "plan:'bar',width:10,depth:8,floors:1,level:3.3,"
                "points:[[0,0],[1,0],[1,1],[0,1]]}}};"
                "for(const p of d) expand(house,p);"
                "console.log('OK',d.length);"
            )
            proc = subprocess.run(  # noqa: S603
                [str(node_bin), "--input-type=module", "-e", js_code],
                input=json.dumps(out_a),
                text=True,
                capture_output=True,
                check=True,
            )
            self.assertEqual(proc.stdout.strip(), "OK 36")


if __name__ == "__main__":
    unittest.main()
