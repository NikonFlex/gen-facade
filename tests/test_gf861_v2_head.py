import torch
from torch import nn

from tools.hybrid.gf6 import qwen
from tools.hybrid.gf861.v2.probes.local_cpu import ChunkedHead


def test_chunking_preserves_order_and_dynamic_int8_logits():
    torch.manual_seed(861)
    torch.set_num_threads(2)
    full = nn.Linear(32, 110, bias=False, dtype=torch.bfloat16)
    sample = torch.randn((1, 3, 32))
    expected = qwen._quantize_linear(full, qwen._per_channel_qconfig())(sample)
    head = ChunkedHead(full, 32)
    assert head(sample).shape == (1, 3, 110)
    torch.testing.assert_close(head(sample), expected, atol=1e-5, rtol=1e-5)
