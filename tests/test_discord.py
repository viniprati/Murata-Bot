import re
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from discord.ext import commands

from cogs.inventario.cog import TABLES
from cogs.tecnicas.catalog import GUIDES, ORNAMENTS, TECHNIQUES, check_access, technique_text
from cogs.tecnicas.views import OrnamentView
from game import ROLLS, GameError
from utils import card


async def test_catalogo_completo(bot, member):
    assert len(bot.cogs) == 7 and len(bot.persistent_views) == 2
    assert len(TECHNIQUES) >= 535 and len(GUIDES) >= 30
    assert set(TABLES) == set(ROLLS) | {"rolls-iniciais"}
    for name, entry in TECHNIQUES.items():
        assert bot.get_command(name) == bot.get_command("tecnica")
        assert entry["responses"]
        for response in entry["responses"]:
            assert response["weight"] > 0
            text = technique_text({"responses": [response]}, member)
            assert 0 < len(text) <= 2000
            assert not re.search(r"\$\w|\{opcao\d|\{autor\}", text)
        if "button" in entry:
            view = OrnamentView(member.id, entry)
            assert len(view.children[0].label) <= 80
            assert len(ORNAMENTS[entry["button"]["key"]]) <= 2000
    for data in [*GUIDES.values(), *(item for table in TABLES.values() for item in table)]:
        result = card(data, member)
        assert 0 < len(result.description) <= 4096 and len(result.title) <= 256
        assert result.image.url.startswith("https://")
        assert "$" not in str(result.to_dict())


def test_requisitos_acumulados():
    water = TECHNIQUES["agua11"]
    with pytest.raises(GameError):
        check_access(water, 1, set())
    with pytest.raises(GameError):
        check_access(water, 1, {1014642555020906516})
    check_access(water, 1, {1014642555020906516, 1115067113552482315})


async def test_ajuda_ficha_e_botoes(invoke, member):
    assert "Murata" in (await invoke("!ajuda")).call_args.kwargs["embed"].title
    msg = await invoke("-STATUS")
    view = msg.call_args.kwargs["view"]
    assert len(view.children) == 3
    i = SimpleNamespace(user=member, response=AsyncMock(), data={"custom_id": "itens"})
    assert await view.interaction_check(i)
    await view.children[2].callback(i)
    assert "Itens" in i.response.edit_message.call_args.kwargs["embed"].title
    i.user = SimpleNamespace(id=22)
    assert not await view.interaction_check(i)


async def test_rolagem_e_tecnicas(invoke, member, bot):
    for name in ["!prod", "!PRODÍGIO"]:
        await invoke(name)
    with pytest.raises(commands.CommandInvokeError, match="insuficiente"):
        await invoke("!prodigio")
    with pytest.raises(commands.CommandInvokeError, match="cargo"):
        await invoke("-agua1")
    member.roles.append(SimpleNamespace(id=1014642555020906516))
    for name in ["-agua 1", "-AgUa1", "-ÁGUA1", "!tecnica água1"]:
        msg = await invoke(name)
        assert "Minamogiri" in msg.call_args.args[0]
    await invoke("-marca agua")
    await invoke("!último-roll")
    async with bot.db.session(1) as db:
        assert (await db.player(member.id))["MarcaRoll"] == 1


async def test_marca_consume_roll_sem_exibir_saldo(invoke, bot, member):
    marca = (await invoke("!marca")).call_args.kwargs["embed"]
    assert all(field.name != "Rolls restantes" for field in marca.fields)
    async with bot.db.session(member.guild.id) as db:
        assert (await db.player(member.id))["MarcaRoll"] == 0
    resp = (await invoke("!resp")).call_args.kwargs["embed"]
    assert any(field.name == "Rolls restantes" for field in resp.fields)


async def test_permissoes_e_comandos(invoke, bot, member):
    target = member.mention
    with pytest.raises(commands.MissingPermissions):
        await invoke(f"-setar {target} vida 50")
    member.guild_permissions.manage_nicknames = True
    await invoke(f"-setar {target} all 70")
    await invoke(f"!setinv {target} ts 2")
    await invoke("!usar ts")
    await invoke(f"!addroll {target} família-oni + 1")
    await invoke(f"!sethab mundo transparente {target}")
    await invoke(f"!sethab remove {target} 6")
    await invoke(f"!sethab {target} 19")
    with pytest.raises(commands.CheckFailure):
        await invoke("!resetartudo 1")
    async with bot.db.session(1) as db:
        p = await db.player(member.id)
        assert p["Fôlego"] == 70 and p["Timeskip"] == 1 and p["FamOniRoll"] == 4
        assert await db.skills(member.id) == [19]
    member.guild.id = 2
    with pytest.raises(commands.CheckFailure):
        await invoke("!status")


async def test_cargo_registrador_de_teste(invoke, bot, member):
    target = member.mention
    member.roles.append(SimpleNamespace(id=1582944150746304602))
    assert not member.guild_permissions.manage_nicknames
    help_message = await invoke("!ajuda")
    fields = {f.name for f in help_message.call_args.kwargs["embed"].fields}
    assert {"Registros", "Registradores"} <= fields
    assert not {"Vagas", "Recomeçar"} & fields

    await invoke(f"!setar {target} vida 120")
    await invoke(f"-setinv {target} ts 1")
    await invoke(f"!sethab {target} 6")
    await invoke(f"!setfamilia {target} Kamado")
    await invoke(f"!logs {target}")
    await invoke(f"!historico {target} vida")
    await invoke(f"!transacoes {target}")
    await invoke(f"!registrarhab {target}")
    await invoke("!habusuarios")
    async with bot.db.session(1) as db:
        assert (await db.player(member.id))["Vida"] == 120
        assert await db.skills(member.id) == [6]
        assert (await db.affiliations(member.id))["familias"] == ["Kamado"]

    for command in ("!sethabmax 6 40", f"!resetar {target}", "!habsetup force", "!resetartudo 1"):
        with pytest.raises(commands.CheckFailure):
            await invoke(command)
    member.guild.id = 2
    with pytest.raises(commands.CheckFailure):
        await invoke(f"!setar {target} vida 0")
    member.guild.id = 1
    member.roles.pop()
    with pytest.raises(commands.MissingPermissions):
        await invoke(f"!setar {target} vida 0")
    help_message = await invoke("!ajuda")
    assert "Registradores" not in {f.name for f in help_message.call_args.kwargs["embed"].fields}


async def test_rollback_cargo_indisponivel(invoke, member, bot):
    member.guild.get_role = lambda role: None
    member.guild_permissions.manage_nicknames = True
    await invoke(f"!setinv {member.mention} slotfam 1")
    with pytest.raises(commands.CommandInvokeError, match="Cargo"):
        await invoke("!usar slotfam")
    with pytest.raises(commands.CommandInvokeError, match="Cargo"):
        await invoke(f"!setvip {member.mention} rui")
    async with bot.db.session(1) as db:
        p = await db.player(member.id)
        assert p["StatusExtra"] == 0 and p["SlotFam"] == 1


async def test_vip_duplicado_e_remocao(invoke, member, bot):
    from config import VIP_ROLES

    role = SimpleNamespace(id=VIP_ROLES["akaza"], is_assignable=lambda: True)
    member.guild.get_role = lambda uid: role
    member.guild.fetch_member = AsyncMock(return_value=member)
    member.guild_permissions.manage_nicknames = True
    member.add_roles = AsyncMock(side_effect=lambda r, **kw: member.roles.append(r))
    member.remove_roles = AsyncMock(side_effect=lambda r, **kw: member.roles.remove(r))
    cmd = f"!setvip {member.mention} akaza"
    await invoke(cmd)
    with pytest.raises(commands.CommandInvokeError, match="já tem"):
        await invoke(cmd)
    async with bot.db.session(1) as db:
        assert (await db.player(member.id))["StatusExtra"] == 120
    await invoke(cmd + " remove")
    async with bot.db.session(1) as db:
        assert (await db.player(member.id))["StatusExtra"] == 0


async def test_confirmacao_e_escopo_do_reset(invoke, member, bot):
    member.guild.owner_id = member.id
    async with bot.db.session(1) as db:
        await db.save(member.id, {"Pontos": 900, "MarechiRoll": 0, "MarcaRoll": 0})
    async with bot.db.session(2) as db:
        await db.save(member.id, {"Pontos": 77})
    with pytest.raises(commands.CommandInvokeError, match="Confirme"):
        await invoke("!resetartudo")
    async with bot.db.session(1) as db:
        assert (await db.player(member.id))["Pontos"] == 900
    await invoke("!resetartudo 1")
    async with bot.db.session(1) as db:
        player = await db.player(member.id)
        assert (player["Pontos"], player["MarechiRoll"], player["MarcaRoll"]) == (0, 0, 0)
    async with bot.db.session(2) as db:
        assert (await db.player(member.id))["Pontos"] == 77


async def test_ornamento_uso_unico(invoke, member):
    member.roles.append(SimpleNamespace(id=1014651158150783039))
    view = (await invoke("-akaza10")).call_args.kwargs["view"]
    interaction = SimpleNamespace(user=member, response=AsyncMock(), followup=AsyncMock())
    await view.children[0].callback(interaction)
    assert member.mention in interaction.followup.send.call_args.args[0]
    with pytest.raises(GameError, match="ativado"):
        await view.children[0].callback(interaction)


async def test_imagem_por_classe(invoke, member, bot):
    await invoke("!imagemstatus https://exemplo.com/perfil.gif")
    with pytest.raises(commands.CommandInvokeError, match="link direto"):
        await invoke("!imagemstatus inválido")
    async with bot.db.session(1) as db:
        p = await db.player(member.id)
        assert p["Apa"] == "https://exemplo.com/perfil.gif" and "ApaOni" not in p
