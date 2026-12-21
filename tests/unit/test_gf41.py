"""Ночная проверка экспериментов gf#860."""
import pytest


def test_camera_center_and_rgb():
    from tools.hybrid.gf41.focus import project, timber
    assert project((0, 0, 0), (0, 0, 0), 10) == pytest.approx((380, 210))
    assert timber((156, 95, 55))
    assert not timber((216, 212, 200))


def test_diverse_not_duplicate():
    from tools.hybrid.gf41.ledger import diversity
    assert diversity([None, None]) == (0, 0)
