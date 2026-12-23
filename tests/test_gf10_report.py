from tools.hybrid.gf10 import report


def value(lux, finish=100, outside=(), strict=True):
    return dict(ok=True, lux=lux, finish=dict(plaster=finish), outside=list(outside),
                a=80, hash=str(lux), windows=2, strict=strict, flags=[True] * 12, privateRays=1)


def test_targets_joint_and_actual_unmodified_rooms():
    base = value(100)
    job = report.JOBS[3]
    assert not report.success(base, value(120, 99), job)
    assert not report.success(base, value(109), job)
    assert not report.success(base, dict(ok=False), job)
    assert report.success(base, value(110), job)
    assert not report.success(base, value(111, outside=["bath"]), dict(job, locked=True))


def test_axes_independent_of_color_width_and_index_order():
    a = dict(kind="window", b=.3, t=2.4, u=2, width=1.2)
    b = dict(a, u=4)
    assert report.axes([[a, b]], 3) == report.axes([[b, dict(a, width=1.5)]], 3)
    assert report.axes([[a, b]], 3) != report.axes([[a, dict(b, u=4.05)]], 3)
    assert report.axes([[a, b]], 3) != report.axes([[a]], 3)


def test_select_prefers_fewer_rooms_on_a_tie_and_keeps_failures():
    job = report.JOBS[0]
    doc = dict(base=value(100))
    choices = [(0, value(120, outside=["bedroom"])), (1, value(106)), (2, dict(ok=False))]
    assert report.best(doc, job, choices)[0] == 1
    assert report.best(doc, job, choices[2:])[0] is None


def test_paired_uses_whole_houses():
    assert report.paired([[1, -1, 0], [0, 0, 0]])["ci"] == [0, 0]
    assert report.paired([[1, 1], [1, 1]])["ci"] == [100, 100]


def test_gallery_includes_stationary_control():
    base = value(100)
    base["finish"].update(brick=100, wood=100)
    d = dict(id="test", base=base, groups={k: [] for k in report.GROUPS})
    page = report.gallery([d])
    assert [r["key"] for r in page["summary"]] == ["edit", "design", "axes"]
    assert all(j["methods"]["axes"]["index"] is None for j in page["jobs"])
