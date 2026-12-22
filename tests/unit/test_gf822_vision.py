import base64
import io
import json

import pytest
import torch
from PIL import Image, ImageDraw

from tools.hybrid.gf821 import change
from tools.hybrid.gf822 import vision


def _png(image):
    stream = io.BytesIO()
    image.save(stream, format="PNG")
    return base64.b64encode(stream.getvalue()).decode()


def _doc():
    reference = Image.new("RGB", (192, 160))
    actual = reference.copy()
    ImageDraw.Draw(actual).rectangle((63, 66, 75, 96), fill="white")
    source = Image.new("RGB", actual.size, "white")
    images = dict(
        source=_png(source), ref=_png(reference), after=_png(actual), removed=_png(reference)
    )
    sample = dict(
        image="after",
        removed="removed",
        pair="p",
        opening=0,
        u=2,
        b=1,
        t=2,
        width=1,
        job="shutters",
        kind="repair",
        yes=True,
        reference="ref",
        source="source",
    )
    return dict(id="h01", samples=[sample], images=images)


def _classifier(x):
    assert not torch.is_grad_enabled()
    amount = x.mean(dim=(1, 2, 3))
    scores = torch.zeros(len(x), len(change.CLASSES))
    scores[:, change.CLASSES.index(change.SAME)] = 0.01
    scores[:, change.CLASSES.index(change.SHUTTERS)] = amount
    scores[:, change.CLASSES.index(change.CAPS)] = amount * 2 - 0.5
    return scores


def test_removing_sample_is_compared_to_both_references(tmp_path, monkeypatch):
    folder = tmp_path / "eyes"
    folder.mkdir()
    (folder / "h01.json").write_text(json.dumps(_doc()))
    monkeypatch.setattr(vision, "COUNT", 1)
    monkeypatch.setattr(vision, "load", lambda path: _classifier)
    vision.evaluate(tmp_path)
    report = json.loads((tmp_path / "vision.json").read_text())
    assert report["rows"] == [
        dict(
            id="h01",
            opening=0,
            kind="repair",
            isolated=["shutters", "same"],
            direct=["caps", "caps"],
        )
    ]
    assert report["isolated"] == change.metrics([("shutters", "shutters", "same")])
    assert report["direct"] == change.metrics([("shutters", "caps", "caps")])


def test_empty_samples_and_missing_houses_have_distinct_outcomes(tmp_path, monkeypatch):
    folder = tmp_path / "eyes"
    folder.mkdir()
    monkeypatch.setattr(vision, "COUNT", 1)
    with pytest.raises(ValueError, match="Incomplete"):
        vision.evaluate(tmp_path)
    path = folder / "h01.json"
    path.write_text(json.dumps(dict(id="h01", samples=[], images={})))
    monkeypatch.setattr(vision, "load", lambda path: _classifier)
    vision.evaluate(tmp_path)
    report = json.loads((tmp_path / "vision.json").read_text())
    assert report == dict(rows=[], isolated=change.metrics([]), direct=change.metrics([]))


def test_restore_original_state_dict_in_eval_mode(tmp_path):
    path = tmp_path / "change.pt"
    state = {}
    for idx, shape in ((0, (8, 1, 3, 3)), (3, (12, 8, 3, 3)), (7, (4, 300))):
        state[f"{idx}.weight"] = torch.zeros(shape)
        state[f"{idx}.bias"] = torch.arange(shape[0], dtype=torch.float32)
    torch.save(state, path)
    net = vision.load(path)
    assert not net.training
    torch.testing.assert_close(net(torch.zeros(1, 1, 40, 40)), torch.arange(4.0)[None, :])


def test_invalid_or_unaligned_frames_are_rejected():
    doc = _doc()
    doc["images"]["source"] = _png(Image.new("RGB", (128, 128)))
    with pytest.raises(ValueError, match="Unaligned"):
        vision.inspect(doc, _classifier)
    doc = _doc()
    doc["samples"][0]["job"] = "flowers"
    with pytest.raises(ValueError, match="shutters"):
        vision.inspect(doc, _classifier)
