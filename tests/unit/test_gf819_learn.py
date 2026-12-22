import pytest
import torch

from tools.hybrid.gf819 import learn


def test_padding_is_invisible_and_winners_split_the_probability_mass():
    features, targets, valid = learn._batch([([[7.0]], [0]), ([[2.0], [1.0], [0.0]], [0, 2])])
    assert features.shape == (2, 3, 1)
    assert targets.tolist() == [[1, 0, 0], [0.5, 0, 0.5]]
    scores = torch.tensor([[1.0, 900, 800], [2, 1, 0]], requires_grad=True)
    loss = learn._loss(scores, targets, valid)
    expected = -scores[1].log_softmax(0)[[0, 2]].mean() / 2
    torch.testing.assert_close(loss, expected)
    loss.backward()
    assert scores.grad[0].tolist() == [0, 0, 0]


def test_reproducible_learning_and_checkpoint_order():
    groups = [
        ([[1, 0], [1, 1], [1, 1]], [1, 2]),
        ([[0, 0], [0, 1]], [0]),
        ([[0, 1]], [0]),
    ]
    state = torch.get_rng_state()
    model = learn.fit(groups)
    assert not model.training
    assert torch.equal(torch.get_rng_state(), state)
    for param, repeat in zip(model.parameters(), learn.fit(groups).parameters(), strict=True):
        assert torch.equal(param, repeat)
    loaded = learn.network(2)
    loaded.load_state_dict(model.state_dict())
    assert learn.predict(loaded, groups[0][0]) == [1, 2, 0]
    assert learn.predict(loaded, groups[1][0]) == [0, 1]
    assert learn.predict(loaded, groups[2][0]) == [0]


@pytest.mark.parametrize("winners", [[], [-1], [1], [0, 0], [False]])
def test_invalid_labels_are_rejected(winners):
    with pytest.raises(ValueError):
        learn.fit([([[1]], winners)])


@pytest.mark.parametrize("features", [[], [[]], [[float("nan")]], [[1], [2, 3]], [[1, 2]]])
def test_bad_candidate_features_are_rejected(features):
    with pytest.raises(ValueError):
        learn.fit([([[1]], [0]), (features, [0])])
    with pytest.raises(ValueError):
        learn.predict(learn.network(1), features)
