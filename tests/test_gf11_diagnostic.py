from tools.hybrid.gf11 import diagnostic, report


def slot(u, **fields):
    d = dict(
        tag="seed", locations={(1, 1, "id"): [u]}, windows=1, living=150,
        other=100, rays=5, shape=True, extra=True,
    )
    return report.Slot(**(d | fields))


def test_drop_only_alignment_preserves_all_other_constraints():
    q = dict(failRate=.10, aligned=[1, 4], rhythm=[0, 0])
    assert diagnostic.without_alignment(slot(0, shape=False), q)
    assert not diagnostic.without_alignment(slot(0, shape=False), dict(q, rhythm=[1, 4]))
    assert not diagnostic.without_alignment(slot(0, shape=False), dict(q, failRate=.11))
    assert not diagnostic.without_alignment(slot(0, living=140), q)
    assert not diagnostic.without_alignment(slot(0, rays=6), q)


def test_lighting_privacy_trade_requires_opposing_objectives():
    clear = slot(1, living=165, other=110, rays=5)
    assert diagnostic.light_privacy(clear, slot(2, rays=4))
    assert not diagnostic.light_privacy(clear, slot(2))
    assert not diagnostic.light_privacy(clear, slot(2, rays=4, living=180, other=140))
    assert not diagnostic.light_privacy(clear, slot(2, rays=4, living=160, other=109))
