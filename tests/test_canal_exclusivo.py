from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import discord
import pytest
from discord.ext import commands

import config
from cogs.ajuda.views import GuideSearch
from cogs.missoes.regras import RANKS, destinations
from cogs.tecnicas.catalog import TECHNIQUES, check_access
from database import Database
from game import DEFAULTS
from utils import channel_allowed

GUILD = 873215664553361478
CHANNEL = 1586032043698163883


@pytest.fixture(autouse=True)
def night_vision(bot, member, monkeypatch):
    member.guild.id = GUILD
    member.roles.clear()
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


async def test_todos_os_comandos_e_tecnicas_so_no_teste(bot, member, invoke, monkeypatch):
    ctx = Obj(author=member, guild=member.guild, bot=bot, command=None, channel=Obj(id=CHANNEL))
    for command in bot.walk_commands():
        assert await command.can_run(ctx), command.name
        ctx.channel.id = 8
        with pytest.raises(commands.CheckFailure):
            await command.can_run(ctx)
        ctx.channel.id = CHANNEL
    for entry in TECHNIQUES.values():
        check_access(entry, member.id, set(), guild_id=GUILD)
    for command in ("!agua11", "-auto-divisao", "!akaza10"):
        await invoke(command, channel_id=CHANNEL)
    help_card = (await invoke("!ajuda", channel_id=CHANNEL)).call_args.kwargs["embed"]
    assert "Modo de teste" in help_card.description
    assert {"Registradores", "Vagas", "Recomeçar"} <= {f.name for f in help_card.fields}

    # Mudar ou remover a trava de canal nunca deve liberar a administração no servidor.
    for channels in ({GUILD: 8}, {}):
        monkeypatch.setattr(config, "EXCLUSIVE_CHANNELS", channels)
        assert not config.in_test_mode(GUILD)
        with pytest.raises(commands.MissingPermissions):
            await invoke(f"!nivelmissao {member.mention} 20")
        with pytest.raises(commands.CheckFailure):
            await invoke(f"!resetartudo {GUILD}")


async def test_logs_e_comandos_da_equipe_ficam_no_canal(member, invoke):
    log = Obj(id=9, send=AsyncMock())
    member.guild.get_channel = lambda _: log
    cmd = f"!nivelmissao {member.mention} 20"
    with pytest.raises(commands.CheckFailure):
        await invoke(cmd)
    (await invoke(cmd, channel_id=CHANNEL)).assert_awaited_once()
    log.send.assert_not_awaited()


async def test_botoes_formularios_e_batalha_persistente(bot, member, invoke):
    help_view = (await invoke("!ajuda", channel_id=CHANNEL)).call_args.kwargs["view"]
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
    async with bot.db.primary.session(GUILD) as db:
        await db.bind_mission(key, 9)
    await invoke(f"!canalmissao {key}", channel_id=CHANNEL)
    async with bot.db.session(GUILD) as db:
        assert (await db.mission_channels())[key] == {CHANNEL}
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
    async with bot.db.primary.session(GUILD) as db:
        assert (await db.mission_channels())[key] == {9}
    async with bot.db.session(GUILD) as db:
        assert not await db.mission_channels()
        assert destinations(key, {}, GUILD) == {CHANNEL}
        if key == "boss":
            assert await db.hunt(CHANNEL)
        else:
            assert (await db.panel("luta", member.id))["quest"]["channel"] == CHANNEL


async def test_reset_do_canal_preserva_fichas_reais_e_outro_servidor(bot, member, invoke):
    uid = member.id
    original = DEFAULTS | {"Vida": 765, "Timeskip": 7}
    async with bot.db.primary.session(GUILD) as db:
        await db.save(uid, original)
        await db.set_limit(6, 21)
    async with bot.db.session(config.TEST_GUILD_ID) as db:
        await db.save(uid, {"Vida": 350})

    async with bot.db.session(GUILD) as db:
        assert await db.player(uid) == DEFAULTS
    await invoke(f"!setar {member.mention} all 500", channel_id=CHANNEL)
    await invoke(f"!setinv {member.mention} ts 3", channel_id=CHANNEL)
    await bot.db.donate(GUILD, uid, 66, "Timeskip", "1")
    await invoke("!sethabmax 6 15", channel_id=CHANNEL)
    await invoke("!habsetup force", channel_id=CHANNEL)
    with pytest.raises(commands.CommandInvokeError, match="Confirme"):
        await invoke("!resetartudo", channel_id=CHANNEL)
    async with bot.db.session(GUILD) as db:
        assert (await db.player(uid))["Vida"] == 500
        assert (await db.player(66))["Timeskip"] == 1
    await invoke(f"!resetartudo {GUILD}", channel_id=CHANNEL)
    async with bot.db.session(GUILD) as db:
        assert await db.player(uid) == await db.player(66) == DEFAULTS
        assert await db.history(actor=uid)
    async with bot.db.session(config.TEST_GUILD_ID) as db:
        assert (await db.player(uid))["Vida"] == 350
    # Abrir o arquivo oficial sem o roteamento do bot comprova o isolamento em disco.
    official = Database(bot.db.primary.path)
    await official.open()
    try:
        async with official.session(GUILD) as db:
            assert await db.player(uid) == original
            assert not await db.character(66)
            assert (await db.counts())[6] == (0, 21)
            assert not await db.history(actor=uid)
    finally:
        await official.close()


async def test_rolagens_itens_e_cargos_simulados(bot, member, invoke):
    member.roles.extend([Obj(id=config.VIP_ROLES["rui"]), Obj(id=config.SLOT_ROLES["SlotFam"])])
    for _ in range(3):
        for command in ("!marca", "!usar slotfam", "!usar ts", "!pergaminho"):
            await invoke(command, channel_id=CHANNEL)
    async with bot.db.session(GUILD) as db:
        player = await db.player(member.id)
        assert player["MarcaRoll"] == 1 and player["UltimoRoll"]
        assert player["SlotFam"] == player["Timeskip"] == 0
        assert (await db.progress(member.id))["pergaminhos"] == 3
    vip = f"!setvip {member.mention} rui"
    await invoke(vip, channel_id=CHANNEL)
    await invoke("!status", channel_id=CHANNEL)
    async with bot.db.session(GUILD) as db:
        assert (await db.affiliations(member.id))["vips"] == ["rui"]
    await invoke(vip + " remove", channel_id=CHANNEL)
    await invoke(f"!resetar {member.mention}", channel_id=CHANNEL)
    async with bot.db.session(GUILD) as db:
        assert not (await db.affiliations(member.id))["vips"]
        assert (await db.player(member.id))["StatusExtra"] == 0
    member.add_roles.assert_not_called()
    member.remove_roles.assert_not_called()


async def test_treinos_sobrevivem_ao_reinicio_sem_misturar_bancos(bot, member, invoke):
    async with bot.db.primary.session(GUILD) as db:
        pid = await db.character(66, create=True)
        await db.conn.execute(
            "INSERT INTO treinos VALUES (?, 'pesado', 9, unixepoch(), 1, NULL)", (pid,)
        )
    await invoke("!treino pesado", channel_id=CHANNEL)
    await bot.db.close()
    await bot.db.open()
    cog = bot.get_cog("Missoes")
    await cog.cog_load()
    assert set(cog.heavy) == {(GUILD, member.id)}
    await invoke("!treino simular", channel_id=CHANNEL)
    await invoke("!treino pesado", channel_id=CHANNEL)
    async with bot.db.primary.session(GUILD) as db:
        assert await db.training(66)
        assert not await db.training(member.id)
