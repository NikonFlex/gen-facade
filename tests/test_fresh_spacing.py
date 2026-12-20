"""D9. Независимый перебор малых пролётов и запрет сдвига заданного плана."""
from itertools import product

from tools.hybrid.fresh.spacing import Strip, place, solve


def test_boundaries():
    s = Strip(20, (4, 4), (3, 10))
    assert solve(s, 0) == (1, (3, 10))
    assert place(s, 0, 2) is None
    assert solve(s, 20)[0] == 4


def test_against_enumeration():
    for widths in [(2, 4, 2), (4, 2, 2)]:
        for x in [(2, 7, 11), (3, 8, 12)]:
            s = Strip(15, widths, x)
            for cap in range(4):
                candidates = product(*(range(v-cap, v+cap+1) for v in x))
                truth = max(min(a-widths[0]//2, b-a-3, c-b-(widths[1]+2)//2, 14-c)
                            for a, b, c in candidates)
                assert solve(s, cap)[0] == truth
                assert place(s, cap, truth+1) is None


def test_lock_upper_and_neighbours():
    locked = Strip(20, (4, 4), (3, 10), ((3, 3), (10, 10)))
    assert solve(locked, 20) == (1, (3, 10))
    near = locked._replace(bounds=((0, 20), (10, 10)))
    assert solve(near, 20)[0] == 2


def test_maximum_and_request_are_distinct():
    from tools.hybrid.fresh.spacing import series
    example = series(2, 9)
    run = example['runs'][-2]
    assert run['joint']['gap'] == 835
    assert run['target']['gap'] == 800
    assert run['target']['move'] == 330
    assert run['target']['upper'] < run['joint']['upper']
