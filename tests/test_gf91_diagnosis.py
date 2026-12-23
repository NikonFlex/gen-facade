from tools.hybrid.gf91 import diagnosis, orders


def test_separate_absent_options_incompatible_targets_and_consent():
    job = orders.JOBS[3]
    base = {"lux": 100}
    rows = [{"ok": False}] * 20

    def outcome(lux, finish, rooms=()):
        return dict(ok=True, lux=lux, finish=dict(plaster=finish), outside=list(rooms))

    def classify(locked=False):
        return diagnosis.classify(base, dict(job, locked=locked), rows)

    assert classify() == "no_valid"
    rows[0] = outcome(105, 80)
    assert classify() == "both"
    rows[4] = outcome(110, 75)
    assert classify() == "finish"
    rows[0] = outcome(105, 100)
    assert classify() == "incompatible"
    rows[1] = outcome(120, 100, ["office"])
    assert classify() == "consent_only"
    rows[4] = outcome(105, 100)
    assert classify(True) == "light"
    rows[4] = outcome(110, 100)
    assert classify() == classify(True) == "autonomous"


def test_calls_are_paired_by_house():
    # Opposite differences in the same house must always cancel.
    rows = [dict(net=dict(attempts=[1] * n), fixed=dict(attempts=[1, 2])) for n in [1, 3] * 10]
    assert diagnosis.call_difference(rows) == {"mean": 0.0, "ci": [0.0, 0.0]}
