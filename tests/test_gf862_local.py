import pytest
import torch

from tools.hybrid.gf862.critic import data, local


def test_wall_predictions_are_local():
    m = local.Local()
    x = torch.randn(1, 4, 20)
    a = m(x)
    x[:, 1] += 3
    b = m(x)
    assert a.shape == (1, 4, 4)
    assert torch.equal(a[:, 0], b[:, 0])
    assert not torch.equal(a[:, 1], b[:, 1])
    assert torch.equal(local.harmony(a[:, :2]), local.harmony(a, torch.tensor([[1, 1, 0, 0]])))


def test_no_heldout_family_in_training():
    with pytest.raises(ValueError):
        local.materialize([(None, None, data.HELDOUT_FAMILY)])
