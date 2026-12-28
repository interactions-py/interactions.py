import asyncio

import interactions
from interactions.client.client import Client
from interactions.models.discord.application import Application
from interactions.models.discord.guild import Guild
from tests.consts import (
    SAMPLE_APPLICATION_DATA,
    SAMPLE_CHANNEL_DATA,
    SAMPLE_GUILD_DATA,
    SAMPLE_MESSAGE_DATA,
    SAMPLE_USER_DATA,
)
from tests.utils import generate_dummy_context

from discord_typings import UserData
import pytest

__all__ = ()


@pytest.fixture()
def owner() -> UserData:
    return SAMPLE_USER_DATA()


@pytest.fixture()
def bot(owner: UserData) -> Client:
    bot = Client()
    u = bot.cache.place_user_data(owner)
    bot._app = Application.from_dict(SAMPLE_APPLICATION_DATA(owner), bot)
    bot.owner_ids.add(u.id)
    assert bot.owner is not None
    assert bot.owner is u
    return bot


@pytest.fixture()
def guild(bot: Client) -> Guild:
    return bot.cache.place_guild_data(SAMPLE_GUILD_DATA(guild_id=1234123412341234))


@pytest.mark.asyncio
async def test_checks(bot: Client, guild: Guild) -> None:
    user_id = 121216789012345678
    assert bot.owner is not None
    assert user_id != bot.owner.id

    is_owner = interactions.is_owner()
    assert await is_owner(generate_dummy_context(user_id=bot.owner.id, client=bot)) is True
    assert await is_owner(generate_dummy_context(user_id=user_id, client=bot)) is False

    has_id = interactions.has_id(user_id)
    assert await has_id(generate_dummy_context(user_id=user_id, client=bot)) is True
    assert await has_id(generate_dummy_context(user_id=bot.owner.id, client=bot)) is False

    guild_only = interactions.guild_only()
    bot.cache.place_channel_data(SAMPLE_CHANNEL_DATA(guild_id=guild.id))
    assert await guild_only(generate_dummy_context(guild_id=guild.id, client=bot)) is True
    assert await guild_only(generate_dummy_context(dm=True)) is False

    dm_only = interactions.dm_only()
    assert await dm_only(generate_dummy_context(guild_id=guild.id, client=bot)) is False
    assert await dm_only(generate_dummy_context(dm=True)) is True


def interaction_payload(guild_id: str | None, **extra) -> dict:
    user = SAMPLE_USER_DATA()
    payload = {"id": "1", "token": "token", "locale": "en-US", "channel_id": "123456789012345678", **extra}
    if guild_id is None:
        return {**payload, "user": user}
    return {
        **payload,
        "guild_id": guild_id,
        "member": {"id": user["id"], "user": user, "roles": [], "permissions": "0"},
    }


def message_from_context_menu(bot: Client, guild_id: str | None) -> interactions.Message:
    message = SAMPLE_MESSAGE_DATA()
    data = {
        "id": "2",
        "name": "test",
        "type": 3,
        "target_id": message["id"],
        "resolved": {"messages": {message["id"]: message}},
    }
    payload = interaction_payload(guild_id, type=2, data=data)
    return interactions.ContextMenuContext.from_dict(bot, payload).target


def message_from_component(bot: Client, guild_id: str | None) -> interactions.Message:
    data = {"custom_id": "test", "component_type": 2}
    payload = interaction_payload(guild_id, type=3, data=data, message=SAMPLE_MESSAGE_DATA())
    return interactions.ComponentContext.from_dict(bot, payload).message


@pytest.mark.parametrize("get_message", [message_from_context_menu, message_from_component])
def test_interaction_message_in_guild(bot: Client, guild: Guild, get_message) -> None:
    message = get_message(bot, str(guild.id))
    assert message.guild is guild
    assert isinstance(message.author, interactions.Member)
    assert message.jump_url == f"https://discord.com/channels/{guild.id}/{message._channel_id}/{message.id}"


@pytest.mark.parametrize("get_message", [message_from_context_menu, message_from_component])
def test_interaction_message_in_dm(bot: Client, get_message) -> None:
    message = get_message(bot, None)
    assert message.guild is None
    assert isinstance(message.author, interactions.User)
    assert message.jump_url == f"https://discord.com/channels/@me/{message._channel_id}/{message.id}"


class FakeInteractionHTTP:
    """Answers like Discord does: an interaction can only have one initial response."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.acknowledged = False

    async def post_initial_response(self, payload: dict, *_, **__) -> dict:
        assert not self.acknowledged, "Interaction has already been acknowledged"
        self.acknowledged = True
        self.calls.append(f"initial:{int(payload['type'])}")
        await asyncio.sleep(0.01)
        return {}

    async def _call(self, name: str) -> dict:
        self.calls.append(name)
        await asyncio.sleep(0.01)
        return {"id": "1"}

    async def edit_interaction_message(self, *_, **__) -> dict:
        return await self._call("edit")

    async def post_followup(self, *_, **__) -> dict:
        return await self._call("followup")

    async def get_interaction_message(self, *_, **__) -> dict:
        return await self._call("get")


@pytest.fixture()
def slash_ctx(bot: Client) -> interactions.SlashContext:
    bot.http = FakeInteractionHTTP()
    ctx = interactions.SlashContext(bot)
    ctx.id = interactions.Snowflake(1)
    ctx.token = "token"
    return ctx


@pytest.mark.asyncio
async def test_send_while_auto_defer_is_in_progress(slash_ctx: interactions.SlashContext) -> None:
    auto_defer = interactions.AutoDefer(enabled=True)
    await asyncio.gather(auto_defer.defer(slash_ctx), slash_ctx._send_http_request({"content": "hello"}))

    assert slash_ctx.client.http.calls == ["initial:5", "edit"]
    assert slash_ctx.deferred
    assert slash_ctx.responded


@pytest.mark.asyncio
async def test_auto_defer_while_sending(slash_ctx: interactions.SlashContext) -> None:
    auto_defer = interactions.AutoDefer(enabled=True)
    await asyncio.gather(slash_ctx._send_http_request({"content": "hello"}), auto_defer.defer(slash_ctx))

    assert slash_ctx.client.http.calls == ["initial:4", "get"]
    assert slash_ctx.responded
    assert not slash_ctx.deferred


@pytest.mark.asyncio
async def test_send_several_messages_at_once(slash_ctx: interactions.SlashContext) -> None:
    await asyncio.gather(*(slash_ctx._send_http_request({"content": str(i)}) for i in range(3)))

    assert slash_ctx.client.http.calls == ["initial:4", "get", "followup", "followup"]


@pytest.mark.asyncio
async def test_defer_while_auto_defer_is_in_progress(slash_ctx: interactions.SlashContext) -> None:
    auto_defer = interactions.AutoDefer(enabled=True)
    _, error = await asyncio.gather(auto_defer.defer(slash_ctx), slash_ctx.defer(), return_exceptions=True)

    assert isinstance(error, interactions.errors.AlreadyDeferred)
    assert slash_ctx.client.http.calls == ["initial:5"]
