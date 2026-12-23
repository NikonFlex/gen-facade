import hashlib

import pytest

from tools.hybrid.gf861.audit.seal import attest


def test_only_spelling_of_numpy_can_differ():
    original = b"import numpy as np\na=np.arange(3)\n"
    revised = b"import numpy\na=numpy.arange(3)\n"
    path = "tools/hybrid/gf861/freeze.py"
    digest = hashlib.sha256(original).hexdigest()
    assert attest(path, digest, original) == digest
    assert attest(path, digest, revised) == hashlib.sha256(revised).hexdigest()
    with pytest.raises(ValueError):
        attest(path, digest, revised.replace(b"3", b"4"))
    with pytest.raises(ValueError):
        attest("tools/hybrid/gf861/engine/index.mjs", digest, revised)
