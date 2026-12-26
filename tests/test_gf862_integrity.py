import hashlib

import pytest

from tools.hybrid.gf862 import integrity


def test_changed_artifact_is_not_accepted(tmp_path):
    p = tmp_path / "model.pt"
    p.write_bytes(b"weights")
    sha = hashlib.sha256(p.read_bytes()).hexdigest()
    integrity.check(p, sha)
    p.write_bytes(b"different")
    with pytest.raises(ValueError):
        integrity.check(p, sha)
