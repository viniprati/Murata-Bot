import asyncio
from copy import copy
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock
from urllib.parse import urlsplit

import discord
import pytest
from discord.ext import commands

import config
from cogs.batalhas import cenas, chat, midia, tatica
from cogs.batalhas.combat import MOVES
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
    media = kwargs.get("file")
    if content.startswith((".missao", "!missao", "!luta", "!golpes")):
        assert media is None
    else:
        assert isinstance(media, discord.File) and media.filename.endswith(".gif")
        assert media.fp.getvalue().startswith(b"GIF")
    assert kwargs["reference"].message_id == mid and not kwargs["mention_author"]
    text = sent.call_args.args[0]
    assert 0 < len(text) <= 2000
    return text


async def test_kanoe_por_chat_tecnica_rp_e_recibo(bot, player, invoke):
    await prepare_sheet(bot, player.id)
    old = (await invoke("!agua6", channel_id=CHANNEL)).call_args.args[0]
    start = await play(invoke, player, ".missao kanoe", 20)
    assert "Vigília nos pinheiros" in start and "!desviar" in start
    dodge = await play(invoke, player, "!desviar", 22)
    assert "57K" in dodge and "conseguiu [desviar]" in dodge
    guard = await play(invoke, player, "-defender", 24)
    assert "39K" in guard and "bloqueou o golpe" in guard
    assert "!agua6" in await play(invoke, player, "!golpes água", 26)
    hit = await play(invoke, player, "!Água 6", 28)
    assert "!decapitar" in hit and "180K" in hit and "395K" in hit
    assert "`!agua6`" in hit and "70K de Fôlego" in hit and "Usos 1/3" in hit
    assert "Nejire Uzu" in hit and "O usuário gira o corpo" in hit
    assert "Forma de Defesa" not in hit and "Dano causado **80K**" in hit
    assert hit.count(player.mention) == 1
    with pytest.raises(commands.CommandInvokeError, match="decapitar"):
        await play(invoke, player, "!devorar", 30)
    result = await play(invoke, player, "!decapitar", 32)
    assert "Missão cumprida" in result and "Próxima missão" not in result
    assert "[decapitar]" in result
    async with bot.db.session(GUILD) as db:
        assert (await db.progress(player.id))["concluidas"] == 1
        assert not await db.panel("luta", player.id)
        assert len(await db.activities(player.id)) == 1
    assert old == (await invoke("!agua6", channel_id=CHANNEL, message_id=34)).call_args.args[0]


async def test_cena_do_desvio_corresponde_ao_resultado_e_nao_repete_na_retomada(player, invoke):
    await invoke(".missao kanoe", channel_id=CHANNEL, message_id=10)
    first = await invoke("!desviar", channel_id=CHANNEL, message_id=12)
    assert first.call_args.kwargs["file"].filename == "desvio.gif"
    second = await invoke("-desviar", channel_id=CHANNEL, message_id=14)
    assert second.call_args.kwargs["file"].filename == "desvio-falha.gif"
    text = second.call_args.args[0]
    assert "[Não conseguiu]" in text and "recebido **55K**" in text
    assert "`-desviar`" in text and "Use `!agua6` para atravessar a guarda" in text
    assert await play(invoke, player, "!missao retomar", 16) == text


async def test_cena_sem_permissao_para_anexo_preserva_link_e_turno(player, invoke, gif_download):
    await invoke(".missao hashira2", channel_id=CHANNEL, message_id=10)
    player.guild.me.guild_permissions.attach_files = False
    sent = await invoke("!agua1", channel_id=CHANNEL, message_id=12)
    sent.assert_awaited_once()
    assert not sent.call_args.kwargs.get("embed") and not sent.call_args.kwargs.get("file")
    assert cenas.GIFS["agua1"] in sent.call_args.args[0] and "Turno 2" in sent.call_args.args[0]
    gif_download.assert_not_awaited()


def test_dica_de_guarda_respeita_recarga_limite_e_recurso(member):
    member.guild.id = GUILD
    state = {
        "resource": "Fôlego",
        "pool": 120,
        "capacity": 250,
        "quest": {"key": "kanoe", "category": "rank"},
        "turn": 3,
        "used": {"agua6": 3},
        "ready": {},
    }
    assert "!agua8" in chat.guard_hint(state, tatica.BLOCK, member)
    state["ready"]["agua8"] = 4
    assert "!chama1" in chat.guard_hint(state, tatica.BLOCK, member)
    state["pool"] = 30
    assert "!respirar" in chat.guard_hint(state, tatica.BLOCK, member)
    state.update(resource="Energia", pool=120)
    assert "!leque5" in chat.guard_hint(state, tatica.BLOCK, member)
    assert "!doma7" in chat.guard_hint(state, tatica.EVADE, member)


async def test_anexos_concorrentes_tem_leitura_independente(bot, gif_download):
    animations = bot.get_cog("Batalhas").animations
    url = cenas.GIFS["desvio"]
    a, b = await asyncio.gather(animations.attachment(url), animations.attachment(url))
    gif_download.assert_awaited_once_with(url)
    assert a.fp.read() and b.fp.tell() == 0
    assert a.fp is not b.fp


async def test_falha_do_provedor_usa_gif_local_sem_repetir_download(bot, gif_download):
    animations = bot.get_cog("Batalhas").animations
    gif_download.side_effect = TimeoutError
    for _ in range(2):
        file = await animations.attachment(cenas.GIFS["desvio"])
        assert file.filename == "corte.gif"
        assert file.fp.read() == (midia.LOCAL / "corte.gif").read_bytes()
    gif_download.assert_awaited_once()


async def test_discord_recusou_anexo_so_repete_o_envio_do_texto(player):
    denied = discord.Forbidden(Obj(status=403, reason="Forbidden"), {"code": 50013})
    ctx = Obj(
        bot_permissions=player.guild.me.guild_permissions,
        guild=player.guild,
        channel=Obj(id=CHANNEL),
        message=Obj(id=12),
        send=AsyncMock(side_effect=[denied, Obj(id=13)]),
    )
    file = await midia.Animations().attachment(cenas.animation("agua6"))
    result = await chat.reply(ctx, "rodada", file=file)
    assert result.id == 13 and ctx.send.await_count == 2
    assert "file" not in ctx.send.call_args.kwargs


def test_cenas_de_todos_os_golpes_usam_midia_e_cabem_no_chat(member):
    member.guild.id = GUILD
    state = {
        "resource": "Fôlego",
        "enemy": "oni8",
        "hp": 450,
        "pool": 150,
        "capacity": 250,
        "enemy_hp": 100,
        "turn": 2,
        "end": "",
    }
    for name in MOVES:
        scene, gif = cenas.scene(state, "tecnica", name, member, took_damage=False)
        assert "Night Vision" in scene and member.mention in scene
        assert "{" not in scene and "](" in scene
        assert urlsplit(gif).path.endswith(".gif")
        if gif.startswith(cenas.EFFECTS):
            assert (config.ROOT / "data" / "efeitos_luta" / gif.split("/")[-1]).is_file()
        state["log"] = scene + "\nDano causado **80K** • recebido **55K**."
        assert len(chat.turn_text(state, member)) <= 2000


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
        prefix="!",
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
