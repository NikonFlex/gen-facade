"""gf#855. A preview must be bound to the exact studio project and output path."""

import json
from urllib.parse import quote

import pytest

from tools.hybrid.fresh.corpus33.shoot import check_rows


def card():
    project = {"version": "2.5", "input": {"floors": 1}, "yard": {"grade": 1}}
    return {
        "id": "p1",
        "image": "images/p1.webp",
        "href": "studio/#gf25=" + quote(json.dumps(project)),
        "floors": 1,
    }


def test_preview_rejects_repeated_house_and_image():
    row = card()
    check_rows([row])
    with pytest.raises(ValueError):
        check_rows([row, row])
    with pytest.raises(ValueError):
        check_rows([row, row | {"id": "p2", "image": "images/p2.webp"}])


@pytest.mark.parametrize(
    "changes", [{"image": "images/x.webp"}, {"href": "studio/"}, {"floors": 2}]
)
def test_preview_rejects_unrelated_or_incomplete_card(changes):
    with pytest.raises(ValueError):
        check_rows([card() | changes])
