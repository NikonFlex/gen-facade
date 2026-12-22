from tools.hybrid.gf86 import review


def test_prompts_have_no_gold():
    jobs = review.fresh()
    assert len({j["text"] for j in jobs}) == 30
    assert all(set(j) == {"id", "text", "house"} for j in jobs)
    assert review.rethink(jobs[0], 1, 2) == review.rethink({**jobs[0], "family": 3}, 1, 2)
    assert review.rethink(jobs[0], 1, 1) != review.rethink(jobs[0], 1, 2)


def test_critic_gets_images_without_label_and_no_direct_override():
    from tools.hybrid.gf86 import critic

    assert critic.repair(True, True, [50, 50], [50, 50])
    assert not critic.repair(False, True, [50, 50], [50, 50])
    assert not critic.repair(True, False, [50, 50], [50, 50])
    assert not critic.repair(True, True, [50, 50], [100, 0])
    assert len(critic.cases()) == 15


def test_generated_answer_can_start_with_a_space():
    from tools.hybrid.gf86 import critic

    assert critic.classify([5.58, 6.65, 12.0, 10.1]) is True
    assert critic.classify([5.58, 6.65, 8.0, 10.1]) is False
