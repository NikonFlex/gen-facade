import json

import pytest

from tools.hybrid.gf862.core import inputs


def test_reject_foreign_split_without_decoding(tmp_path):
    p = tmp_path / "doc.json"
    p.write_text('{"id":"x","split":"test","sheet":INVALID}')
    assert inputs.read_allowed(p, "train") is None
    with pytest.raises(ValueError):
        inputs.read_allowed(p, "test")
    p.write_text('{"id":"x","split":"train","plan":{}}')
    assert inputs.read_allowed(p, "train")["id"] == "x"


def test_external_openings_are_not_features():
    side = dict(
        index=0,
        length_m=6,
        forbidden=[dict(x0_m=4, x1_m=4.2)],
        orientation=[0, -1],
        openings=[dict(x_m=2, width_m=1, kind="entrance", external=True)],
    )
    old = inputs.side_segments(side, 0)
    side["openings"].append(dict(x_m=0.3, width_m=1, kind="window", external=True))
    assert inputs.side_segments(side, 0) == old
    assert [(a["lo"], a["hi"]) for a in old] == [(0, 2), (3, 4), (4.2, 6)]
    assert "window" not in json.dumps(old)


def test_matching_keys_handle_scale_and_reversal():
    a = [[0, 0], [1, 0], [1, 2], [0, 2]]
    b = [[x * 2 + 3, y * 2 - 1] for x, y in a[::-1]]
    assert inputs.collision(inputs.keys(b), [inputs.keys(a)])
    assert inputs.keys(a)["plan"] != inputs.keys(b)["plan"]
