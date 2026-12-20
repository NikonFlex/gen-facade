"""D8. Контроль пар на вымышленных домах."""
import pytest

from tools.hybrid.fresh.factorial import audit, build, check, overlap


def test_series():
    report = audit()
    assert report['variants'] == 128
    assert report['pairs'] == [64] * 5
    assert report['perfect75'][3:] == [64, 64]
    assert report['perfect75'][2] == 0


def test_area_and_centre():
    house = build(0, 0)
    check(house)
    house['rows'][0][0][0] += 5
    with pytest.raises(ValueError, match='центр'):
        check(house)
    house = build(1, 0)
    house['rows'][0][0][1] += 10
    with pytest.raises(ValueError, match='площадь'):
        check(house)


def test_matching():
    assert overlap([0, 1200, 900, 1500], [0, 1000, 600, 1800]) == pytest.approx(5 / 7)
    assert overlap([0, 1000, 0, 1000], [1000, 1000, 0, 1000]) == 0


def test_metric_blind_spot():
    report = audit()
    assert report['perfect50'] == [64] * 5
    assert report['perfect75'] == [0, 64, 0, 64, 64]
    assert report['min_iou'] == pytest.approx([0.6, 0.75439, 0.71429, 1, 1])


def test_axes_and_duplicates():
    for index in range(4):
        houses = [build(index, k) for k in range(32)]
        assert len({str(h) for h in houses}) == 32
        for k, house in enumerate(houses):
            xs = [cut[0] for cut in house['rows'][0]]
            mirror = [house['size'][0] - x for x in reversed(xs)]
            assert (xs == mirror) == (not k & 2)
