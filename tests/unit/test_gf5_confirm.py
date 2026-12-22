"""Fresh-data admission checks for gf#782."""

import pytest

from tools.hybrid.gf5 import confirm


def test_revealed_action_cannot_enter_new_round(tmp_path):
    (tmp_path / "rows").mkdir()
    (tmp_path / "rows" / "new.json").write_text("{}")
    with pytest.raises(FileExistsError):
        confirm.blind(tmp_path, ["new"])


def test_damaged_source_not_accepted(tmp_path):
    path = tmp_path / "order.json"
    path.write_text("changed")
    with pytest.raises(ValueError):
        confirm.verify(tmp_path, {"order.json": "wrong checksum"})
