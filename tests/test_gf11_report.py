from tools.hybrid.gf11 import report


def slot(u, *, rooms=1, **change):
    fields = dict(
        tag="seed", locations={(1, 1, "id"): [u] * rooms}, windows=rooms,
        living=150, other=100, rays=5, shape=True, extra=True,
    )
    return report.Slot(**(fields | change))


def test_pairs_ignore_cosmetics_and_enumerate_nontransitive_distance():
    a, b, c = slot(1.0), slot(1.15), slot(1.30)
    assert not report.different(a, b)
    assert not report.different(b, c)
    assert report.different(a, c)
    assert report.different(a, slot(1, rooms=2))
    assert not report.different(a, slot(1, living=200))
    assert report.stats([b, a, c])["pair"]
    assert not report.stats([b, a, c])["far"]


def test_pareto_excludes_dominated_and_tiny_changes():
    a, b, c = slot(1, living=170), slot(1.4, rays=4), slot(2, living=170, rays=4)
    assert report.stats([a, b])["trade"]
    assert not report.stats([a, b, c])["trade"]
    assert not report.stats([slot(1, living=159), b])["trade"]
    assert not report.stats([a, slot(1.1, rays=4)])["trade"]


def test_bounds_and_ablation_are_not_cumulative():
    a, b = slot(1), slot(1.4, other=99)
    assert report.passes(a)
    for key in (dict(living=149), dict(other=99), dict(rays=6), dict(shape=False)):
        assert not report.passes(slot(1, **key))
    assert report.passes(slot(1, extra=False))
    assert not report.passes(slot(1, extra=False), "strict")
    assert report.stats([a, b])["no_light"]
    assert not report.stats([a, b])["no_shape"]
    assert not report.stats([])["pair"]
    assert not report.stats([a, slot(1.4, rays=6, shape=False)])["no_privacy"]


def test_only_occupied_rooms_and_same_storey():
    doc = dict(scene=dict(input=dict(level=3), plan=dict(zones=[
        dict(wall=0, floor=1, use="living", id="a", **{"from": 0, "to": 6}),
        dict(wall=0, floor=2, use="bath", id="b", **{"from": 0, "to": 6}),
    ])))
    o = dict(kind="window", b=.5, u=1, width=1)
    assert report.locations(doc, [[o, dict(o, b=3.5)]]) == {(0, 1, "a"): [1]}


def test_quality_fraction_and_undefined_denominator():
    q = dict(failRate=.10, aligned=[3, 4], rhythm=[0, 0])
    assert report.shape(q)
    assert not report.shape(dict(q, rhythm=[2, 3]))
    assert not report.shape(dict(q, failRate=.11))


def test_reserve_gate_applies_equally_to_two_halves():
    assert report.ready(24, 8, 4)
    assert not report.ready(24, 7, 4)
    assert not report.ready(24, 8, 3)
    assert report.ready(48, 16, 8)
    assert not report.ready(48, 16, 7)


def test_alignment_only_vs_multiple_failures():
    q = dict(failRate=.10, aligned=[2, 4], rhythm=[0, 0])
    assert report.geometry_errors(q) == ["aligned"]
    assert report.geometry_errors(dict(q, rhythm=[1, 2])) == ["rhythm", "aligned"]
