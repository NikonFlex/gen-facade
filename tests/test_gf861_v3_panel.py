import json
from pathlib import Path

from tools.hybrid.gf861.v3.panel import controls, isolated


def test_controls_and_duplicates():
    index = controls()
    assert sum(map(len, index.sources.values())) == 36
    for home in json.loads(Path("outputs/gf861-v2/panel.json").read_bytes())["houses"]:
        assert not isolated(home["plan"]["pts"], index)
