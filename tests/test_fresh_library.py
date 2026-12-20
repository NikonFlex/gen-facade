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


def test_explanations():
    data = cards()
    for c in data:
        assert c["about"] and c["about"] != c["title"]
        assert c["check"] and c["use"]
    assert len({c["about"] for c in data}) == len(data)


def test_trail():
    index = {c["id"]: c for c in cards()}
    for c in index.values():
        for ref in c.get("studies", []):
            assert c["section"] == 2 and index[ref]["section"] == 0
            assert c["id"] in index[ref]["related"].split()
    assert {"V03", "T1", "X5"} <= set(index["43"]["studies"])
    assert index["V01"]["documented"] and not index["V02"]["documented"]
