import pytest

from interactions.client.utils.input_utils import get_args
from interactions.ext.prefixed_commands.command import _PrefixedArgsIterator

__all__ = ()


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("one two", ["one", "two"]),
        ('one "two three" four', ["one", "two three", "four"]),
        ('"one two" "three four"', ["one two", "three four"]),
        ('"one" two "three"', ["one", "two", "three"]),
        ("“one two” “three four”", ["one two", "three four"]),
        # a closing quote of another kind doesn't end the argument
        ("“it’s one” “it’s two”", ["it’s one", "it’s two"]),  # noqa: RUF001
        # unless there is no matching one
        ('“one two" three', ["one two", "three"]),
        # a quote that is never closed is part of the argument
        ('one "two three', ["one", '"two', "three"]),
        ('one "', ["one", '"']),
        ('"" one', ["", "one"]),
    ],
)
def test_quoted_args(text: str, expected: list[str]) -> None:
    assert list(_PrefixedArgsIterator(tuple(get_args(text)))) == expected
