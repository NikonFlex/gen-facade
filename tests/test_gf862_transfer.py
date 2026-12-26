from tools.hybrid.gf862.core import transfer


def test_transfer_keeps_multi_and_ignores_adapted_outputs():
    assert transfer.controls() == ("before", "box", "single", "ar")
