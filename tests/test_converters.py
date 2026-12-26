import pytest

from interactions.client.errors import BadArgument
from interactions.ext.prefixed_commands import PrefixedContext
from interactions.models.internal.converters import MessageConverter, PartialEmojiConverter
from tests.utils import generate_dummy_context

__all__ = ()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("argument", "name", "animated"),
    [
        ("<:thonk:123456789012345678>", "thonk", False),
        ("<a:party_blob:123456789012345678>", "party_blob", True),
    ],
)
async def test_partial_emoji_converter(argument: str, name: str, animated: bool) -> None:
    context = generate_dummy_context()
    emoji = await PartialEmojiConverter().convert(context, argument)

    assert emoji.id == 123456789012345678
    assert emoji.name == name
    assert emoji.animated is animated


@pytest.mark.asyncio
async def test_partial_emoji_converter_invalid() -> None:
    context = generate_dummy_context()
    with pytest.raises(BadArgument):
        await PartialEmojiConverter().convert(context, "not an emoji")


def cached_message_context(dm: bool) -> PrefixedContext:
    """Generates a dummy context whose message is in the cache, so that converting it needs no request."""
    context = generate_dummy_context(dm=dm)
    context.bot.cache.message_cache[(context.channel_id, context.message_id)] = context.message
    return context


@pytest.mark.asyncio
@pytest.mark.parametrize("dm", [True, False])
@pytest.mark.parametrize(
    "argument",
    [
        "{message_id}",
        "{channel_id}-{message_id}",
        "https://discord.com/channels/{guild_id}/{channel_id}/{message_id}",
    ],
)
async def test_message_converter(argument: str, dm: bool) -> None:
    context = cached_message_context(dm)
    argument = argument.format(
        guild_id=context.guild_id or "@me", channel_id=context.channel_id, message_id=context.message_id
    )

    assert await MessageConverter().convert(context, argument) is context.message


@pytest.mark.asyncio
@pytest.mark.parametrize("dm", [True, False])
async def test_message_converter_wrong_guild(dm: bool) -> None:
    context = cached_message_context(dm)
    link = f"https://discord.com/channels/999999999999999999/{context.channel_id}/{context.message_id}"

    with pytest.raises(BadArgument):
        await MessageConverter().convert(context, link)
