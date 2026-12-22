import base64
import io
import json

import pytest
import torch
from PIL import Image

from tools.hybrid.gf821 import vision


@pytest.mark.parametrize(
    ("job", "bounds", "height"),
    [
        ("flowers", (72, 118, 128, 142), 20),
        ("caps", (72, 52, 128, 82), 20),
        ("shutters", (60, 80, 140, 120), 24),
    ],
)
def test_crop_is_one_window_only_with_known_origin_and_no_label_leak(job, bounds, height):
    image = Image.new("RGB", (240, 180))
    image.paste("white", bounds)
    box = dict(u=2, width=1, b=1, t=2, job=job)
    crop = vision.crop(image, dict(box, yes=True, kind="repair", pair="pair1"))
    assert crop.shape == (3, height, 48)
    assert crop.min() == 1
    assert (crop == vision.crop(image, box)).all()
    assert vision.crop(image, dict(box, u=4.5)).max() == 0


def test_horizontal_differences_are_used_only_for_shutters():
    x = torch.zeros((1, 3, 20, 48))
    x[:, :, :, 20:] = 1
    assert vision.edges(x, "shutters")[0, 1, 5, 20] == 1
    assert not vision.edges(x, "caps")[:, 1:].any()
    assert not vision.edges(x, "flowers")[:, 1:].any()


def test_calibration_uses_f1_then_closest_to_half():
    assert vision.calibrate([0.75, 0.65, 0.6], [True, True, False]) == 0.65
    assert vision.calibrate([0.9, 0.2], [True, False]) == 0.5
    with pytest.raises(ValueError):
        vision.calibrate([0.4, 0.6], [False, False])


def png(color):
    data = io.BytesIO()
    Image.new("RGB", (240, 180), color).save(data, format="PNG")
    return base64.b64encode(data.getvalue()).decode()


def panel(folder, key):
    folder.mkdir()
    samples = []
    for job in ("flowers", "caps", "shutters"):
        for i, kind in enumerate(("base", "repair", "negative", "standard", "negative")):
            pair = f"{job}-{(i + 1) // 2}" if i else ""
            samples.append(
                dict(
                    image=str(i % 2),
                    job=job,
                    opening=1,
                    u=2,
                    b=1,
                    t=2,
                    width=1,
                    yes=bool(i % 2),
                    kind=kind,
                    pair=pair,
                )
            )
    doc = dict(id="h01", key=key, samples=samples, images={"0": png("black"), "1": png("white")})
    (folder / "h01.json").write_text(json.dumps(doc))


def test_training_without_test_data_and_frozen_prediction(tmp_path, monkeypatch):
    monkeypatch.setattr(vision, "COUNT", 1)
    panel(tmp_path / "train", "t1")
    panel(tmp_path / "dev", "d1")
    dev = tmp_path / "dev" / "h01.json"
    dev.write_text(dev.read_text().replace("repair", "standard"))
    vision.train(tmp_path)
    panel(tmp_path / "test", "e1")
    vision.evaluate(tmp_path)
    result = json.loads((tmp_path / "predictions.json").read_text())
    assert [r["index"] for r in result["cases"]] == list(range(15))
    assert all(r["id"] == "h01" for r in result["cases"])
    for row in result["cases"]:
        job = ("flowers", "caps", "shutters")[row["index"] // 5]
        assert row["found"] == (row["score"] >= result["thresholds"][job])
    for key in ("fixed", "calibrated"):
        data = result["confusion"][key]
        assert sum(data["jobs"]["caps"].values()) == 5
        assert sum(data["kinds"]["negative"].values()) == 6
        assert sum(data["byJobKind"]["flowers"]["repair"].values()) == 1
    path = tmp_path / "test" / "h01.json"
    original = path.read_text()
    path.write_text(original.replace('"e1"', '"d1"'))
    with pytest.raises(ValueError, match="contour"):
        vision.evaluate(tmp_path)
    path.write_text(original)
    for name in ("fit.json", "caps.pt", "dev/h01.json"):
        path = tmp_path / name
        payload = path.read_bytes()
        path.write_bytes(payload + b" ")
        with pytest.raises(ValueError, match="digest"):
            vision.evaluate(tmp_path)
        path.write_bytes(payload)


@pytest.mark.parametrize("stage", ["standard", "repair"])
def test_uncovered_window_on_a_partially_decorated_wall_has_no_pair(stage):
    sample = dict(
        image="a",
        job="flowers",
        kind=stage,
        pair="",
        yes=False,
        u=2,
        b=1,
        t=2,
        width=1,
        opening=1,
    )
    doc = dict(id="h01", images=dict(a=png("white")), samples=[sample])
    [(ref, _)] = list(vision._samples(doc))
    assert ref["index"] == 0 and not ref["yes"]
