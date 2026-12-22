"""Small counterexamples for the three-step agent, gf#782."""

import pytest

from tools.hybrid.gf6 import pilot


def scene(light=200, rays=4):
    return dict(
        ok=True,
        result=dict(living=light, privateRays=rays),
        menu=[dict(id=i, risk=False, margin=20, affected=1) for i in range(10)],
        project={},
    )


def test_best_survives_rejection_and_weaker_attempt():
    run = pilot.Run(scene())
    run.observe(0, scene(220))
    assert run.score == pytest.approx(5)
    run.observe(4, dict(ok=False, reason="bad"))
    assert run.path == [0] and run.used == [0, 4]
    run.observe(3, scene(210))
    assert run.path == [0] and run.score == pytest.approx(5)
    with pytest.raises(ValueError):
        run.observe(7, scene(500))


def test_accepted_changes_compose_and_cannot_repeat_an_action():
    run = pilot.Run(scene())
    run.observe(1, scene(220))
    with pytest.raises(ValueError):
        run.observe(1, scene(250))
    run.observe(5, scene(220, 2))
    assert run.path == [1, 5]
    assert run.score == pytest.approx(30)


def test_blind_has_no_post_action_observation():
    yes, no = pilot.Run(scene()), pilot.Run(scene())
    assert yes.prompt(False) == yes.prompt(True)
    response = scene(250, 1)
    response["menu"][3]["risk"] = True
    yes.observe(4, response)
    no.observe(4, dict(ok=False, reason="corner"))
    assert yes.prompt(False) != no.prompt(False)
    assert yes.prompt(True) == no.prompt(True)
    assert yes.prompt(False) != yes.prompt(True)


def test_choice_cannot_use_tried_numbers_or_silent_fallback():
    assert pilot.choose([0, 2, 1] + [0] * 7, [1]) == 2
    with pytest.raises(ValueError):
        pilot.choose([0, float("nan")] + [0] * 8, [])
    with pytest.raises(ValueError):
        pilot.choose([0] * 9, [])


def test_zero_rays_is_not_a_privacy_improvement():
    run = pilot.Run(scene(100, 0))
    run.observe(4, scene(400, 0))
    assert run.score == 50


def test_control_reacts_to_failed_side_and_does_not_repeat_width():
    run = pilot.Run(scene())
    assert pilot.decision(run) == 0
    run.observe(0, scene(250))
    assert pilot.decision(run) == 3
    run.observe(3, dict(ok=False, reason="corner"))
    assert pilot.decision(run) == 4


def test_training_rejects_test_house():
    from tools.hybrid.gf6 import controls

    with pytest.raises(ValueError):
        controls.training_row(None, dict(split="test"))


def test_policy_is_called_between_real_observations():
    from tools.hybrid.gf6 import experiment

    events = []

    def ask(prompt):
        events.append(prompt)
        return [float(i) for i in range(10)]

    def simulate(path):
        events.append(path)
        if path[-1] == 8:
            return dict(ok=False, reason="grid")
        return scene(225)

    hist = experiment.llm_run(scene(), simulate, ask, blind=False)
    assert [step["action"] for step in hist] == [9, 8, 7]
    assert [step["accepted"] for step in hist] == [True, False, False]
    assert events[1::2] == [[9], [9, 8], [9, 7]]
    assert "grid" in events[4]
    events.clear()
    experiment.llm_run(scene(), simulate, ask, blind=True)
    assert "grid" not in events[4] and "225" not in events[4]
