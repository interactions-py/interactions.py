import re

import pytest

from interactions.client.utils.text_utils import mentions

__all__ = ()


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("world", True),
        ("World", False),
        (re.compile(r"hello"), True),
        (re.compile(r"wor[a-z]+"), True),
        (re.compile(r"WORLD", re.IGNORECASE), True),
        (re.compile(r"^world"), False),
        (re.compile(r"mars"), False),
    ],
)
def test_mentions_finds_query_anywhere_in_text(query: "str | re.Pattern[str]", expected: bool) -> None:
    assert mentions("hello world", query) is expected
