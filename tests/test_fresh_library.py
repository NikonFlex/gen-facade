from urllib.parse import urlparse

from tools.hybrid.fresh.library import cards, render


def test_library():
    items = cards()
    assert [sum(c["section"] == k for c in items) for k in range(3)] == [148, 105, 85]
    assert len({c["id"] for c in items}) == len(items)
    for c in items:
        assert c["title"] and c["body"]
        if c["section"] != 2:
            assert c["links"]
        for label, url in c["links"]:
            assert label and urlparse(url).scheme in ("http", "https") and urlparse(url).netloc
        assert "](" not in str(c)
    assert "4,89" in next(c for c in items if c["id"] == "V01")["body"]


def test_escape():
    assert "</script><img" not in render([dict(title="</script><img")])
