import asyncio
from copy import copy
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import pytest
from discord.ext import commands

import config
from cogs.missoes.ficha_teste import prepare_sheet
from game import GameError

GUILD = config.NIGHT_VISION_ID
CHANNEL = config.TEST_CHANNEL_ID


@pytest.fixture
def player(member, bot, monkeypatch):
    monkeypatch.setattr(config, "ALLOWED_GUILD_IDS", {GUILD, 1})
    member.guild.id = GUILD
    member.roles.clear()
    return member


async def play(invoke, member, content, mid):
    sent = await invoke(content, member, channel_id=CHANNEL, message_id=mid)
    sent.assert_awaited_once()
    kwargs = sent.call_args.kwargs
    assert not kwargs.get("view") and not kwargs.get("embed")
    assert kwargs["reference"].message_id == mid and not kwargs["mention_author"]
    text = sent.call_args.args[0]
    assert 0 < len(text) <= 2000
    return text


async def test_kanoe_por_chat_tecnica_rp_e_recibo(bot, player, invoke):
    await prepare_sheet(bot, player.id)
    old = (await invoke("!agua6", channel_id=CHANNEL)).call_args.args[0]
    start = await play(invoke, player, ".missao kanoe", 20)
    assert "Vigília nos pinheiros" in start and "!desviar" in start
    assert "57K" in await play(invoke, player, "!desviar", 22)
    assert "39K" in await play(invoke, player, "-defender", 24)
    assert "!agua6" in await play(invoke, player, "!golpes água", 26)
    hit = await play(invoke, player, "!Água 6", 28)
    assert "!decapitar" in hit and "180K" in hit and "395K" in hit
    with pytest.raises(commands.CommandInvokeError, match="decapitar"):
        await play(invoke, player, "!devorar", 30)
    result = await play(invoke, player, "!decapitar", 32)
    assert "Missão cumprida" in result and "Próxima missão" not in result
    async with bot.db.session(GUILD) as db:
        assert (await db.progress(player.id))["concluidas"] == 1
        assert not await db.panel("luta", player.id)
        assert len(await db.activities(player.id)) == 1
    assert old == (await invoke("!agua6", channel_id=CHANNEL, message_id=34)).call_args.args[0]


async def test_consulta_erro_e_recuperacao_oni(bot, player, invoke):
    await prepare_sheet(bot, player.id)
    start = await play(invoke, player, ".missao oni1", 10)
    assert "Energia" in start
    assert "!leque5" in await play(invoke, player, "!golpes", 12)
    assert "!agua6" in await play(invoke, player, "!golpes todos", 14)
    with pytest.raises(commands.CommandInvokeError, match="só de RP"):
        await play(invoke, player, "!agua11", 16)
    async with bot.db.session(GUILD) as db:
        assert (await db.panel("luta", player.id))["revision"] == 0
        assert await db.panel_message("luta", player.id) == 11
    assert "!descansar" in await play(invoke, player, "!tecnica soco", 18)
    with pytest.raises(commands.CommandInvokeError, match="descansar"):
        await play(invoke, player, "!respirar", 20)
    assert "250K" in await play(invoke, player, "!descansar", 22)
    assert "!devorar" in await play(invoke, player, "!agua6", 24)
    assert "Missão cumprida" in await play(invoke, player, "!devorar", 26)


async def test_semana_mesma_escola_e_fuga(bot, player, invoke):
    await play(invoke, player, ".missao semanal-humano", 10)
    assert "Escola" in await play(invoke, player, "!agua1", 12)
    with pytest.raises(commands.CommandInvokeError, match="escola"):
        await play(invoke, player, "!chama1", 14)
    assert "Fuga" in await play(invoke, player, "!fugir", 16)
    async with bot.db.session(GUILD) as db:
        assert not await db.panel("luta", player.id)
        assert (await db.progress(player.id))["semanal_ate"] > 0


async def test_luta_livre_chat_e_botoes_antigos_bloqueados(bot, player, invoke):
    await play(invoke, player, "!luta oni8", 10)
    battle = bot.get_cog("Batalhas")
    event = Obj(guild_id=GUILD, user=player, channel_id=CHANNEL, message=Obj(id=11))
    with pytest.raises(GameError, match="chat"):
        await battle.handle(event, "luta", "atacar", revision=0)
    await play(invoke, player, "!soco", 12)
    await play(invoke, player, "!respirar", 14)
    await play(invoke, player, "!fugir", 16)
    async with bot.db.session(GUILD) as db:
        assert not await db.activities(player.id)
    with pytest.raises(commands.CheckFailure):
        await invoke("!atacar", channel_id=8)
    player.guild.id = 1
    async with bot.db.session(1) as db:
        await db.save(player.id, {"Vida": 300, "Velocidade": 35})
    sent = await invoke("!luta oni8")
    assert sent.call_args.kwargs["view"] is not None
    await invoke("!soco", message_id=12)
    async with bot.db.session(1) as db:
        assert (await db.panel("luta", player.id))["revision"] == 0


async def test_mensagem_repetida_e_rodadas_concorrentes(bot, player, invoke):
    await play(invoke, player, ".missao hashira2", 10)
    results = await asyncio.gather(
        *(play(invoke, player, "!atacar", 12) for _ in range(2)), return_exceptions=True
    )
    assert sum(isinstance(r, commands.CommandInvokeError) for r in results) == 1
    with pytest.raises(commands.CommandInvokeError, match="rodada já passou"):
        await play(invoke, player, "!atacar", 12)
    async with bot.db.session(GUILD) as db:
        state = await db.panel("luta", player.id)
        assert state["revision"] == 1
        assert state["enemy_hp"] == 410
        assert await db.panel_message("luta", player.id) == 13


async def test_envio_falhou_retomar_sem_cobrar_duas_vezes(bot, player, invoke):
    await play(invoke, player, ".missao hashira2", 10)
    ctx = Obj(
        guild=player.guild,
        channel=Obj(id=CHANNEL),
        author=player,
        message=Obj(id=12),
        bot_permissions=player.guild.me.guild_permissions,
        send=AsyncMock(side_effect=TimeoutError),
    )
    with pytest.raises(TimeoutError):
        await bot.get_cog("Batalhas").chat_turn(ctx, "agua1")
    with pytest.raises(GameError, match="rodada já passou"):
        await bot.get_cog("Batalhas").chat_turn(ctx, "agua1")
    assert "Turno 2" in await play(invoke, player, "!missao retomar", 14)
    async with bot.db.session(GUILD) as db:
        state = await db.panel("luta", player.id)
        assert state["pool"] == 970 and state["used"]["agua1"] == 1


async def test_usuarios_simultaneos_recebem_apenas_os_proprios_turnos(bot, player, invoke):
    async def duel(i):
        member = copy(player)
        member.id = player.id + i
        member.mention = f"<@{member.id}>"
        mid = 1000 + 100 * i
        await play(invoke, member, ".missao kanoe", mid)
        command = "!agua1" if i % 2 else "!desviar"
        text = await play(invoke, member, command, mid + 2)
        assert member.mention in text
        return member.id, mid + 3

    users = await asyncio.gather(*(duel(i) for i in range(32)))
    async with bot.db.session(GUILD) as db:
        for i, (uid, mid) in enumerate(users):
            state = await db.panel("luta", uid, mid)
            assert state["revision"] == 1
            assert state["enemy_hp"] == (5 if i % 2 else 60)
            assert state["pool"] == (970 if i % 2 else 1000)
