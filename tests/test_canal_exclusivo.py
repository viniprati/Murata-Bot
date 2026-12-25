from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import discord
import pytest
from discord.ext import commands

import config
from cogs.ajuda.views import GuideSearch
from cogs.missoes.regras import NARRATOR, RANKS, destinations
from utils import channel_allowed

GUILD = 873215664553361478
CHANNEL = 1586032043698163883


@pytest.fixture(autouse=True)
def night_vision(bot, member, monkeypatch):
    member.guild.id = GUILD
    monkeypatch.setattr(config, "ALLOWED_GUILD_IDS", {GUILD, config.TEST_GUILD_ID})


async def test_comandos_e_erros_so_no_canal_exato(bot, member, invoke, monkeypatch):
    for command in ("!ajuda", "-status", "!marca"):
        with pytest.raises(commands.CheckFailure):
            await invoke(command)
        (await invoke(command, channel_id=CHANNEL)).assert_awaited_once()
    thread = Obj(id=8, parent_id=CHANNEL)
    ctx = Obj(guild=member.guild, channel=thread, send=AsyncMock())
    assert not await bot.can_run(ctx)
    await bot.on_command_error(ctx, commands.CheckFailure())
    ctx.guild = None
    assert not await bot.can_run(ctx)
    await bot.on_command_error(ctx, commands.NoPrivateMessage())
    ctx.send.assert_not_awaited()
    assert channel_allowed(config.TEST_GUILD_ID, 8)
    monkeypatch.setattr(config, "ALLOWED_GUILD_IDS", {config.TEST_GUILD_ID})
    assert not channel_allowed(GUILD, CHANNEL)
    monkeypatch.setattr(config, "ALLOWED_GUILD_IDS", set())
    assert not channel_allowed(GUILD, 8)


async def test_logs_ficam_no_canal_e_permissoes_continuam_valendo(member, invoke):
    log = Obj(id=9, send=AsyncMock())
    member.guild.get_channel = lambda _: log
    cmd = f"!nivelmissao {member.mention} 20"
    with pytest.raises(commands.MissingPermissions):
        await invoke(cmd, channel_id=CHANNEL)
    member.guild_permissions.manage_nicknames = True
    with pytest.raises(commands.CheckFailure):
        await invoke(cmd)
    (await invoke(cmd, channel_id=CHANNEL)).assert_awaited_once()
    log.send.assert_not_awaited()


async def test_botoes_formularios_e_batalha_persistente(bot, member, invoke):
    help_view = (await invoke("!ajuda", channel_id=CHANNEL)).call_args.kwargs["view"]
    member.guild_permissions.manage_nicknames = True
    pvp = (await invoke("!pvp", channel_id=CHANNEL)).call_args.kwargs["view"]
    event = Obj(
        guild_id=GUILD,
        channel_id=8,
        user=member,
        client=bot,
        message=Obj(id=11),
        response=AsyncMock(),
    )
    form = GuideSearch(help_view)
    for control in (help_view, form, pvp):
        assert not await control.interaction_check(event)
    button = next(b for b in pvp.children if "proximo" in b.custom_id)
    await button.callback(event)
    assert not event.response.mock_calls
    event.channel_id = CHANNEL
    for control in (help_view, form, pvp):
        assert await control.interaction_check(event)
    await button.callback(event)
    event.response.edit_message.assert_awaited_once()


async def test_atividade_fora_do_canal_nao_interrompe_treino(bot, member, invoke):
    await invoke("!treino pesado", channel_id=CHANNEL)
    cog = bot.get_cog("Missoes")
    await cog.on_message(Obj(author=member, guild=member.guild, channel=Obj(id=8), content="oi"))
    event = Obj(
        user=member, guild_id=GUILD, channel_id=8, type=discord.InteractionType.component, data={}
    )
    await cog.on_interaction(event)
    async with bot.db.session(GUILD) as db:
        assert await db.training(member.id)
    event.channel_id = CHANNEL
    await cog.on_interaction(event)
    async with bot.db.session(GUILD) as db:
        assert not await db.training(member.id)


@pytest.mark.parametrize("key", ["mizunoto", "mizunoe", "semanal", "boss"])
async def test_missoes_usam_o_canal_exclusivo_sem_apagar_destinos(bot, member, invoke, key):
    rank = key if key in RANKS else "mizunoe"
    member.roles.extend([Obj(id=int(RANKS[rank]["role"])), Obj(id=NARRATOR)])
    member.guild_permissions.manage_guild = True
    async with bot.db.session(GUILD) as db:
        await db.bind_mission(key, 9)
        assert destinations(key, await db.mission_channels(), GUILD) == {CHANNEL}
        await db.save(member.id, {"Vida": 200, "Velocidade": 30, "Fôlego": 150})
        progress = await db.progress(member.id)
        progress.update(nivel=20, pergaminhos=1)
        await db.save_progress(member.id, progress)
    with pytest.raises(commands.CommandInvokeError, match="exclusivo"):
        await invoke(f"!canalmissao {key} padrao", channel_id=CHANNEL)
    page = "rank" if key in RANKS else key
    menu = (await invoke(f"!missoes {page}", channel_id=CHANNEL)).call_args.kwargs
    assert f"<#{CHANNEL}>" in str(menu["embed"].to_dict())
    if key == "boss":
        await invoke(f"!boss invocar {member.mention}", channel_id=CHANNEL)
    elif key == "semanal":
        event = Obj(user=member, channel=Obj(id=CHANNEL), message=Obj(id=11), response=AsyncMock())
        await menu["view"].children[0].callback(event)
        event.response.edit_message.assert_awaited_once()
    else:
        await invoke(f"!missao {key}", channel_id=CHANNEL)
    async with bot.db.session(GUILD) as db:
        assert (await db.mission_channels())[key] == {9}
        if key == "boss":
            assert await db.hunt(CHANNEL)
        else:
            assert (await db.panel("luta", member.id))["quest"]["channel"] == CHANNEL
