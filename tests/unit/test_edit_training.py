"""Локальные команды не должны обучать перезаписи всей палитры."""

from genfacade.train import edit_training


def test_single_material_commands() -> None:
    records = edit_training.commands()
    assert len({r.prompt for r in records}) >= 150
    for record in records:
        patch = record.response.patch.model_dump(exclude_none=True)
        assert set(patch) == {"materials"}
        (target,) = patch["materials"].values()
        assert len(target) == 1
        assert record.state and record.prompt not in record.response.reply
