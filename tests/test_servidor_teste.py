from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from discord.ext import commands

import config
from cogs.tecnicas.catalog import TECHNIQUES, check_access
from game import DEFAULTS
from utils import allowed


@pytest.fixture
def tester(bot, member, monkeypatch):
    monkeypatch.setattr(config, "ALLOWED_GUILD_IDS", frozenset({1, config.TEST_GUILD_ID}))
    member.guild.id = config.TEST_GUILD_ID
    member.roles.clear()
    return member


async def test_acesso_sem_cargos_apenas_no_servidor_teste(bot, tester, invoke):
    assert config.TEST_GUILD_ID == 1442105700246491189
    assert not allowed(None) and not allowed(2)
    ctx = SimpleNamespace(author=tester, guild=tester.guild, bot=bot, command=None)
    for command in bot.walk_commands():
        assert await command.can_run(ctx), command.name
    for entry in TECHNIQUES.values():
        check_access(entry, tester.id, set(), guild_id=tester.guild.id)

    await invoke("-agua11")
    await invoke("-auto-divisao")
    panel = (await invoke("-akaza10")).call_args.kwargs["view"]
    interaction = SimpleNamespace(user=tester, response=AsyncMock(), followup=AsyncMock())
    await panel.children[0].callback(interaction)
    interaction.followup.send.assert_awaited_once()
    help_card = (await invoke("!ajuda")).call_args.kwargs["embed"]
    assert {"Registradores", "Vagas", "Recomeçar"} <= {f.name for f in help_card.fields}

    tester.guild.id = 1
    for name in ("-agua11", "-auto-divisao", "-akaza10"):
        with pytest.raises(commands.CommandInvokeError):
            await invoke(name)
    for name in ("!setar", "!resetar", "!resetartudo", "!sethabmax", "!habsetup", "!pvp"):
        with pytest.raises(commands.CheckFailure):
            await invoke(name)


async def test_luta_e_pvp_no_servidor_teste(bot, tester, invoke):
    await invoke(f"!setar {tester.mention} all 150")
    await invoke("!luta oni5")
    cog = bot.get_cog("Batalhas")
    interaction = SimpleNamespace(
        user=tester,
        guild_id=tester.guild.id,
        channel_id=8,
        message=SimpleNamespace(id=11),
        response=AsyncMock(),
    )
    await cog.handle(interaction, "luta", "habilidades")
    details = interaction.response.send_message.call_args.kwargs["embed"]
    assert "`agua1`" in details.description
    await cog.handle(interaction, "luta", "tecnica", {"move": "agua1"})
    async with bot.db.session(tester.guild.id) as db:
        assert (await db.panel("luta", tester.id))["pool"] == 120
    await invoke("!luta reset")
    await invoke("!pvp")
    await cog.handle(interaction, "pvp", "proximo")
    async with bot.db.session(tester.guild.id) as db:
        assert (await db.panel("pvp", 8))["turn"] == 2


async def test_ficha_sem_cargo_de_classe_no_teste(bot, tester, invoke):
    await invoke("!imagemstatus https://example.org/me.png")
    await invoke(f"!setinv {tester.mention} statusextra 5")
    await invoke("!usar statusextra 3")
    async with bot.db.session(tester.guild.id) as db:
        player = await db.player(tester.id)
        assert player["Apa"] == "https://example.org/me.png"
        assert player["Fôlego"] == 3 and player["StatusExtra"] == 2
    assert not tester.roles
    tester.guild.id = 1
    with pytest.raises(commands.CommandInvokeError, match="cargo"):
        await invoke("!imagemstatus https://example.org/me.png")


async def test_reset_de_teste_preserva_o_mesmo_usuario_no_oficial(bot, tester, invoke):
    original = DEFAULTS | {"Vida": 350, "Pontos": 87, "Timeskip": 4}
    async with bot.db.session(1, command="importacao") as db:
        await db.save(tester.id, original)
        await db.change_family(tester.id, "Kamado")
        await db.set_limit(6, 9)
        await db.change_skill(tester.id, 6)
        await db.save_panel("luta", tester.id, 33, {"turn": 2})

    async with bot.db.session(tester.guild.id) as db:
        assert await db.player(tester.id) == DEFAULTS
        assert not await db.ranking()
        assert not await db.skills(tester.id)
        assert not (await db.affiliations(tester.id))["familias"]
        assert not await db.panel("luta", tester.id)

    await invoke(f"!setar {tester.mention} vida 100")
    await invoke(f"!setinv {tester.mention} ts 2")
    await invoke("!sethabmax 6 17")
    await invoke("!habsetup force")
    with pytest.raises(commands.CommandInvokeError, match="Confirme"):
        await invoke("!resetartudo 1")
    await invoke(f"!resetartudo {tester.guild.id}")
    async with bot.db.session(tester.guild.id) as db:
        assert await db.player(tester.id) == DEFAULTS
        assert await db.history(actor=tester.id)
        assert await db.transactions(tester.id)
    async with bot.db.session(1) as db:
        assert await db.player(tester.id) == original
        assert await db.ranking() == [(tester.id, 87)]
        assert (await db.affiliations(tester.id))["familias"] == ["Kamado"]
        assert (await db.counts())[6] == (1, 9)
        assert (await db.panel("luta", tester.id))["turn"] == 2
        assert not await db.history(actor=tester.id)
        assert not await db.transactions(tester.id)
