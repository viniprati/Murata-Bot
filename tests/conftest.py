from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import discord
import pytest

import config
from database import Database
from main import Murata


@pytest.fixture
async def database(tmp_path):
    db = Database(tmp_path / "test.sqlite3")
    await db.open()
    try:
        yield db
    finally:
        await db.close()


@pytest.fixture
def gif_download():
    return AsyncMock(return_value=b"GIF89a...;")


@pytest.fixture
async def bot(tmp_path, monkeypatch, gif_download):
    monkeypatch.setattr(config, "ALLOWED_GUILD_IDS", frozenset({1}))
    async with Murata(tmp_path / "bot.sqlite3") as client:
        await client.setup_hook()
        # O discord.py recarrega os módulos de cada extensão ao iniciar o bot.
        monkeypatch.setattr(client.get_cog("Batalhas").animations, "fetch", gif_download)
        client._connection.user = SimpleNamespace(id=999)
        yield client


@pytest.fixture
def member():
    guild = SimpleNamespace(
        id=1,
        owner_id=100,
        get_channel=lambda k: None,
        me=SimpleNamespace(guild_permissions=discord.Permissions.all()),
    )
    user = Mock(
        spec=discord.Member,
        id=123456789012345678,
        display_name="Murata",
        guild=guild,
        bot=False,
        mention="<@123456789012345678>",
        roles=[SimpleNamespace(id=config.HUMAN)],
        display_avatar=SimpleNamespace(url="https://example.org/av.png"),
        guild_permissions=discord.Permissions.none(),
    )
    guild.get_member = lambda uid: user if uid == user.id else None
    return user


@pytest.fixture
def invoke(bot, member):
    async def run(content, author=None, *, channel_id=8, message_id=10):
        message = SimpleNamespace(
            id=message_id,
            author=author or member,
            content=content,
            guild=member.guild,
            channel=SimpleNamespace(
                id=channel_id,
                mention=f"<#{channel_id}>",
                type=discord.ChannelType.text,
                permissions_for=lambda who: who.guild_permissions,
            ),
            _state=bot._connection,
            mentions=[member],
            attachments=[],
        )
        ctx = await bot.get_context(message)
        assert ctx.command is not None, content
        ctx.send = AsyncMock(return_value=SimpleNamespace(id=message_id + 1))
        await ctx.command.invoke(ctx)
        return ctx.send

    return run
