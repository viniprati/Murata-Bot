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
    ctx = SimpleNamespace(
        author=tester, guild=tester.guild, channel=SimpleNamespace(id=8), bot=bot, command=None
    )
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


async def test_luta_sem_ficha_libera_todas_as_tecnicas_so_no_teste(bot, tester, invoke):
    sent = await invoke("!luta")
    assert "Teste" in sent.call_args.kwargs["embed"].footer.text
    cog = bot.get_cog("Batalhas")
    event = SimpleNamespace(
        user=tester,
        guild_id=tester.guild.id,
        channel_id=8,
        message=SimpleNamespace(id=11),
        response=AsyncMock(),
    )
    await cog.handle(event, "luta", "habilidades")
    details = event.response.send_message.call_args.kwargs["embed"]
    async with bot.db.session(tester.guild.id) as db:
        state = await db.panel("luta", tester.id)
        assert state["hp"] > 0 and state["attack"] > 0 and state["pool"] > 0
        assert all(f"`{key}`" in details.description for key in await db.moves())
        assert "`-mundo-transparente`" in details.description and len(details.description) <= 4096
    await cog.handle(event, "luta", "tecnica", {"move": "akaza3"})
    async with bot.db.session(tester.guild.id) as db:
        assert (await db.panel("luta", tester.id))["pool"] == state["pool"] - 30
        assert await db.player(tester.id) == DEFAULTS
    tester.guild.id = 1
    with pytest.raises(commands.CommandInvokeError, match="Vida e Velocidade"):
        await invoke("!luta")


async def test_luta_com_ficha_parcial_e_pvp_sem_vida(bot, tester, invoke):
    await invoke(f"!setar {tester.mention} velocidade 47")
    await invoke("!luta oni8")
    async with bot.db.session(tester.guild.id) as db:
        state = await db.panel("luta", tester.id)
        assert state["attack"] == 47 and state["hp"] > 0
        pvp = {"fighters": {}}
        await bot.get_cog("Batalhas").add_member(
            db, pvp, {"name": tester.mention, "maximum": "", "hp": ""}
        )
        assert pvp["fighters"]["1"]["hp"] == state["hp"]
        assert await db.player(tester.id) == DEFAULTS | {"Velocidade": 47}


async def test_vip_e_slot_sem_cargos_do_servidor_oficial(bot, tester, invoke):
    vip = f"!setvip {tester.mention} rui"
    await invoke(vip)
    await invoke("!status")
    with pytest.raises(commands.CommandInvokeError, match="já tem"):
        await invoke(vip)
    await invoke(f"!resetar {tester.mention}")
    async with bot.db.session(tester.guild.id) as db:
        assert (await db.affiliations(tester.id))["vips"] == ["rui"]
        assert (await db.player(tester.id))["StatusExtra"] > 0
    await invoke(vip + " remove")
    await invoke(f"!setinv {tester.mention} slotfam 1")
    sent = await invoke("!usar slotfam")
    assert "simulado" in sent.call_args.kwargs["embed"].description
    async with bot.db.session(tester.guild.id) as db:
        assert not (await db.affiliations(tester.id))["vips"]
        assert (await db.player(tester.id))["SlotFam"] == 0
        assert (await db.player(tester.id))["StatusExtra"] == 0
    tester.add_roles.assert_not_called()
    tester.remove_roles.assert_not_called()


async def test_hablist_conta_neutras_sem_cargo_no_servidor_teste(tester, invoke):
    await invoke(f"!sethab {tester.mention} 8")
    card = (await invoke("!hablist neutra")).call_args.kwargs["embed"]
    assert "Humanos **1/7** · Onis **0/7**" in card.description
