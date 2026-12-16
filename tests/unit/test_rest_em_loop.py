"""Тесты вспомогательной обвязки многораундового ReST-EM (gf#617)."""

import json
from pathlib import Path

from tools.rest_em_loop import copy_val_split, train_toml


def test_copy_val_split_copies_only_val_and_never_test(tmp_path: Path):
    """В папку раунда ReST-EM попадает только Split.VAL — никогда TRAIN и никогда TEST."""
    src = tmp_path / "src_manual"
    dst = tmp_path / "dst_manual"
    src.mkdir()
    dst.mkdir()

    for name, split in (("h_train", "train"), ("h_val_1", "val"), ("h_val_2", "val"),
                        ("h_test", "test")):
        (src / f"{name}.json").write_text(json.dumps({"id": name, "split": split}))
    (src / "_manifest.json").write_text(json.dumps({"source": "manual"}))
    (dst / "picked_0.json").write_text(json.dumps({"id": "picked_0", "split": "train"}))

    copied = copy_val_split(src, dst)
    assert copied == 2
    files = sorted(p.name for p in dst.glob("*.json"))
    assert files == ["h_val_1.json", "h_val_2.json", "picked_0.json"]


def test_train_toml_sets_init_skip_longer_save_every_and_mix(tmp_path: Path):
    """Конфиг раунда задаёт init, skip_longer, save_every=1 и примесь синтетики."""
    init = tmp_path / "base.pt"
    text = train_toml(init, epochs=3, lr="5e-5", mix=1500)
    assert 'epochs = 3' in text
    assert 'lr = 5e-5' in text
    assert 'save_every = 1' in text
    assert 'skip_longer = true' in text
    assert f'init = "{init}"' in text
    assert '[fit.mix]' in text
    assert 'synthetic = 1500' in text
