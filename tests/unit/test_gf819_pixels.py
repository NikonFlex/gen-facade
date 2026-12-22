import base64
import io
import json

import pytest
from PIL import Image

from tools.hybrid.gf819 import pixels


def png(*dots):
    image = Image.new("RGB", (len(dots), 1))
    image.putdata(dots)
    stream = io.BytesIO()
    image.save(stream, format="PNG")
    return base64.b64encode(stream.getvalue()).decode()


def test_pixel_threshold_is_inclusive_symmetric_and_counts_once():
    left = png((7, 0, 7), (0, 8, 0), (0, 0, 0), (255, 255, 255))
    right = png((0, 7, 0), (0, 0, 0), (0, 0, 8), (0, 0, 0))
    assert pixels.compare(left, right) == {"pixels": 3, "fraction": 0.75}
    assert pixels.compare(right, left) == pixels.compare(left, right)
    assert pixels.compare(left, left) == {"pixels": 0, "fraction": 0.0}
    with pytest.raises(ValueError, match="размер"):
        pixels.compare(left, png((1, 0, 0)))


def test_gallery_summary_and_cache(tmp_path, monkeypatch, capsys):
    black = (0, 0, 0)
    images = {"dark": png(black, black), "lit": png(black, (32, 0, 0))}
    first = dict(image="dark", s=10, reduce=False)
    direct = dict(image="lit", s=20, reduce=False)
    case = dict(id="h01", job="wood", allowed=True, base=first, direct=direct)
    cases = [
        dict(case, net=dict(direct, s=90, reduce=True)),
        dict(case, job="brick", net=dict(first, s=20, reduce=True)),
        dict(case, job="plaster", net=dict(direct, s=10)),
    ]
    data = dict(cases=cases, images=images)
    file = tmp_path / "example.json"
    file.write_text(json.dumps(data))
    monkeypatch.setattr(pixels, "GALLERY", file)
    pixels.main()
    report = json.loads(capsys.readouterr().out)
    totals = report["totals"]
    assert totals["cases"] == 3 and totals["pairs"] == 3
    assert totals["reduced"] == 2 and totals["reducedChanged"] == 1
    assert totals["base"]["improved"] == 2
    assert totals["base"]["improvedUnchanged"] == 1
    assert totals["direct"]["improved"] == 1
    assert totals["direct"]["minImprovedPercent"] == 0
    assert report["cases"][1]["direct"]["pixels"] == 1
    assert report["cases"][1]["base"]["pixels"] == 0


def test_min_percent_distinguishes_no_gain_from_no_pixels():
    base = dict(image="a", s=75)
    net = dict(image="b", s=100, reduce=False)
    case = dict(id="h01", job="plaster", allowed=False, base=base, direct=net, net=net)
    black = (0, 0, 0)
    images = dict(a=png(black, black), b=png(black, (255, 0, 0)))
    totals = pixels.summarize(dict(cases=[case], images=images))["totals"]
    assert totals["base"]["minImprovedPercent"] == 50
    assert totals["direct"]["minImprovedPercent"] is None
