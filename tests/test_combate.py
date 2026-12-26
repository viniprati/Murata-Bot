import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import discord
import pytest
from discord.ext import commands

import config
from cogs.batalhas.combat import (
    FIGHT,
    MOVES,
    add_fighter,
    known_abilities,
    start_fight,
    take_turn,
    update_pvp,
)
from cogs.tecnicas.catalog import TECHNIQUES
from game import DEFAULTS, GameError

PLAYER = DEFAULTS | {"Vida": 280, "Velocidade": 30, "Fôlego": 150, "Energia": 200}
WATER = 1014642555020906516


@pytest.mark.parametrize(
    ("action", "dice", "loss", "dealt"),
    [
        ("atacar", (5, 1, 1), 25, 30),
        ("atacar", (7, 6, 1), 0, 0),
        ("atacar", (8, 5, 1), 0, 15),
        ("atacar", (10, 7, 1), 0, 0),
        ("atacar", (9, 6, 1), 0, 30),
        ("defender", (1, 1, 5), 13, 0),
        ("defender", (1, 1, 6), 0, 0),
        ("desviar", (6, 1, 7), 0, 15),
        ("desviar", (6, 1, 6), 25, 0),
    ],
)
def test_regras_de_rodada(action, dice, loss, dealt):
    state = start_fight(PLAYER, set(), "oni1")
    take_turn(state, action, 10, set(), dice=dice)
    assert (state["hp"], state["enemy_hp"]) == (280 - loss, 30 - dealt)
    assert PLAYER["Vida"] == 280


def test_fim_da_luta():
    s = start_fight(PLAYER | {"Vida": 20}, set(), "oni1")
    with pytest.raises(GameError):
        take_turn(s, "finalizar", 10, set())
    take_turn(s, "atacar", 10, set(), dice=(1, 1, 1))
    assert s["hp"] == 1
    with pytest.raises(GameError):
        take_turn(s, "fugir", 10, set())
    take_turn(s, "finalizar", 10, set())
    assert s["end"]
    with pytest.raises(GameError):
        take_turn(s, "atacar", 10, set())


def test_tecnica_recursos_e_limites():
    assert set(MOVES) <= TECHNIQUES.keys()
    assert set(FIGHT["abilities"]) <= TECHNIQUES.keys()
    s = start_fight(PLAYER, {WATER}, "oni8")
    with pytest.raises(GameError):
        take_turn(s, "tecnica", 10, set(), "agua1")
    assert s["turn"] == 1
    for _ in range(2):
        take_turn(s, "tecnica", 10, {WATER}, "agua1", dice=(9, 2, 1))
    assert s["pool"] == 90 and s["enemy_hp"] == 235
    with pytest.raises(GameError, match="limite"):
        take_turn(s, "tecnica", 10, {WATER}, "agua1")
    take_turn(s, "recuperar", 10, set(), dice=(9, 1, 1))
    assert s["pool"] == 150
    assert "marca-agua" in known_abilities({WATER}, [20])
    oni = start_fight(PLAYER, {config.ONI, 1115075795141005374}, "oni6")
    assert oni["resource"] == "Energia" and oni["recovery"] == 300
    with pytest.raises(GameError, match="outro recurso"):
        take_turn(oni, "tecnica", 10, {WATER}, "agua1")


def test_pvp():
    s = {"turn": 1, "fighters": {}}
    for i in range(6):
        add_fighter(s, str(i), "100", "")
    with pytest.raises(GameError):
        add_fighter(s, "outro", "20", "")
    update_pvp(s, "vida", {"slot": "1", "change": "-120"})
    assert s["fighters"]["1"]["hp"] == 0
    update_pvp(s, "vida", {"slot": "1", "change": "+25"})
    assert s["fighters"]["1"]["hp"] == 25
    values = {"slot": "1", "name": "água1", "uses": "2", "cooldown": "1", "active": "3"}
    update_pvp(s, "habilidade", values)
    with pytest.raises(GameError, match="recarga"):
        update_pvp(s, "habilidade", values)
    update_pvp(s, "proximo", {})
    move = s["fighters"]["1"]["skills"]["agua1"]
    assert move["active"] == 2 and move["cooldown"] == 0
    update_pvp(s, "habilidade", values)
    update_pvp(s, "proximo", {})
    with pytest.raises(GameError, match="usos"):
        update_pvp(s, "habilidade", values)
    update_pvp(s, "remover", {"slot": "3"})
    assert "3" not in s["fighters"]


@pytest.mark.parametrize("via_cargo", [False, True])
async def test_painel_e_modal(bot, member, invoke, via_cargo):
    if via_cargo:
        member.roles.append(SimpleNamespace(id=config.TEST_REGISTRAR_ROLE_ID))
    else:
        member.guild_permissions.manage_nicknames = True
    await invoke("!pvp 10")
    cog = bot.get_cog("Batalhas")
    i = SimpleNamespace(
        user=member, guild_id=1, channel_id=8, message=SimpleNamespace(id=11), response=AsyncMock()
    )
    await cog.handle(i, "pvp", "adicionar")
    modal = i.response.send_modal.call_args.args[0]
    assert isinstance(modal, discord.ui.Modal)
    values = {"name": "Oni", "maximum": "50", "hp": ""}
    await cog.handle(i, "pvp", "adicionar", values, modal.revision)
    assert "Oni" in i.response.edit_message.call_args.kwargs["embed"].fields[0].value
    with pytest.raises(GameError, match="mudou"):
        await cog.handle(i, "pvp", "adicionar", values, modal.revision)
    if via_cargo:
        member.roles.pop()
    else:
        member.guild_permissions.manage_nicknames = False
    with pytest.raises(GameError):
        await cog.handle(i, "pvp", "proximo")


async def test_dono_e_mensagem_da_luta(bot, member, invoke):
    async with bot.db.session(1) as db:
        await db.save(member.id, PLAYER)
    sent = await invoke("!luta")
    view = sent.call_args.kwargs["view"]
    assert isinstance(view, discord.ui.View) and len(view.children) == 7
    cog = bot.get_cog("Batalhas")
    i = SimpleNamespace(
        user=member, guild_id=1, channel_id=8, message=SimpleNamespace(id=12), response=AsyncMock()
    )
    with pytest.raises(GameError):
        await cog.handle(i, "luta", "fugir")
    i.message.id = 11
    i.user = SimpleNamespace(id=44)
    with pytest.raises(GameError):
        await cog.handle(i, "luta", "fugir")
    i.user = member
    await cog.handle(i, "luta", "fugir")
    assert i.response.edit_message.call_args.kwargs["view"] is None
    async with bot.db.session(1) as db:
        assert await db.panel("luta", member.id) is None
        assert await db.player(member.id) == PLAYER


async def test_clique_duplo_avanca_so_um_turno(bot, member, invoke):
    member.guild_permissions.manage_nicknames = True
    view = (await invoke("!pvp 5")).call_args.kwargs["view"]
    button = next(b for b in view.children if "proximo" in b.custom_id)

    def click():
        return SimpleNamespace(
            client=bot,
            user=member,
            guild_id=1,
            channel_id=8,
            message=SimpleNamespace(id=11),
            data={"custom_id": button.custom_id},
            response=AsyncMock(is_done=Mock(return_value=False)),
        )

    first, second = click(), click()
    await asyncio.gather(button.callback(first), button.callback(second))
    # O mesmo botão também deve ser recusado se o clique só chegar após a edição.
    delayed = click()
    await button.callback(delayed)
    delayed.response.edit_message.assert_not_awaited()
    assert "mudou" in delayed.response.send_message.call_args.args[0]
    async with bot.db.session(1) as db:
        state = await db.panel("pvp", 8, 11)
        assert (state["turn"], state["revision"]) == (2, 1)
    assert sum(i.response.edit_message.await_count for i in (first, second)) == 1
    assert sum(i.response.send_message.await_count for i in (first, second)) == 1


async def test_botao_persistente_recarregado_pelo_discord(bot, member, invoke):
    member.guild_permissions.manage_nicknames = True
    view = (await invoke("!pvp")).call_args.kwargs["view"]
    components = [discord.components.ActionRow(data) for data in view.to_components()]
    button = next(b for row in components for b in row.children if "proximo" in b.custom_id)
    await bot.reload_extension("cogs.batalhas")
    edited = asyncio.Event()
    interaction = SimpleNamespace(
        client=bot,
        user=member,
        guild_id=1,
        channel_id=8,
        message=SimpleNamespace(id=11, flags=discord.MessageFlags(), components=components),
        data={"custom_id": button.custom_id, "component_type": button.type.value},
        response=AsyncMock(edit_message=AsyncMock(side_effect=lambda **kwargs: edited.set())),
    )
    bot._connection._view_store.dispatch_view(button.type.value, button.custom_id, interaction)
    await asyncio.wait_for(edited.wait(), 2)
    async with bot.db.session(1) as db:
        assert (await db.panel("pvp", 8, 11))["turn"] == 2


async def test_falha_no_envio_preserva_apenas_painel_anterior(bot, member):
    cog = bot.get_cog("Batalhas")
    ctx = SimpleNamespace(
        guild=member.guild,
        author=member,
        send=AsyncMock(side_effect=TimeoutError),
        message=SimpleNamespace(id=10),
    )
    with pytest.raises(TimeoutError):
        await cog.open_panel(ctx, "pvp", 8, "5")
    async with bot.db.session(1) as db:
        assert await db.panel("pvp", 8) is None
        await db.save_panel("pvp", 8, 7, {"turn": 4, "fighters": {}, "limit": 5})
    with pytest.raises(TimeoutError):
        await cog.open_panel(ctx, "pvp", 8, "retomar")
    async with bot.db.session(1) as db:
        assert (await db.panel("pvp", 8, 7))["turn"] == 4
    ctx.send = AsyncMock(return_value=SimpleNamespace(id=11))
    await cog.open_panel(ctx, "pvp", 8, "retomar")
    async with bot.db.session(1) as db:
        assert (await db.panel("pvp", 8, 11))["turn"] == 4
        with pytest.raises(GameError, match="substituído"):
            await db.panel("pvp", 8, 7)


async def test_missao_legada_incompleta_permite_reset(bot, member, invoke):
    async with bot.db.session(1) as db:
        await db.save_panel("luta", member.id, 7, {"turn": 1})
    with pytest.raises(commands.CommandInvokeError, match="!luta reset"):
        await invoke("!luta retomar")
    await invoke("!luta reset")
    async with bot.db.session(1) as db:
        assert await db.panel("luta", member.id) is None


async def test_painel_ocupado_nao_executa_clique_atrasado(bot, member, invoke, monkeypatch):
    member.guild_permissions.manage_nicknames = True
    await invoke("!pvp")
    cog = bot.get_cog("Batalhas")
    monkeypatch.setattr("cogs.batalhas.cog.PANEL_DB_WAIT", 0.02)
    interaction = SimpleNamespace(
        user=member, guild_id=1, channel_id=8, message=SimpleNamespace(id=11), response=AsyncMock()
    )
    async with asyncio.timeout(2), bot.db.session(2):
        with pytest.raises(GameError, match="ocupado"):
            await cog.handle(interaction, "pvp", "proximo")
    async with bot.db.session(1) as db:
        assert (await db.panel("pvp", 8))["turn"] == 1
    await cog.handle(interaction, "pvp", "proximo")
    async with bot.db.session(1) as db:
        assert (await db.panel("pvp", 8))["turn"] == 2


@pytest.mark.parametrize("resume", [False, True])
@pytest.mark.parametrize(
    "guild,channel", [(1, 8), (config.NIGHT_VISION_ID, config.TEST_CHANNEL_ID)]
)
async def test_reset_durante_envio_nao_reabre_missao(bot, member, resume, guild, channel):
    member.guild.id = guild
    cog = bot.get_cog("Batalhas")
    async with bot.db.session(guild) as db:
        await db.save(member.id, PLAYER)
        if resume:
            await db.save_panel("luta", member.id, 9, start_fight(PLAYER, set(), "oni1"))

    async def send(*args, **kwargs):
        async with bot.db.admin(guild, 100, "resetartudo") as db:
            await db.reset_all()
        return SimpleNamespace(id=11, edit=AsyncMock())

    ctx = SimpleNamespace(
        guild=member.guild,
        channel=SimpleNamespace(id=channel),
        bot_permissions=member.guild.me.guild_permissions,
        author=member,
        send=send,
        message=SimpleNamespace(id=10),
    )
    with pytest.raises(GameError, match="encerrad"):
        await cog.open_panel(ctx, "luta", member.id, "retomar" if resume else "oni1")
    async with bot.db.session(guild) as db:
        assert await db.panel("luta", member.id) is None


async def test_tecnica_usa_mesmo_contador_para_apelidos(bot, member, invoke):
    member.roles.append(SimpleNamespace(id=1014647922102653008))
    async with bot.db.session(1) as db:
        await db.save(member.id, PLAYER | {"Vida": 1000})
    await invoke("!luta oni8")
    cog = bot.get_cog("Batalhas")
    interaction = SimpleNamespace(
        user=member, guild_id=1, channel_id=8, message=SimpleNamespace(id=11), response=AsyncMock()
    )
    for move in ("-chamas1", "Chama 1", "chama1"):
        await cog.handle(interaction, "luta", "tecnica", {"move": move})
    with pytest.raises(GameError, match="limite"):
        await cog.handle(interaction, "luta", "tecnica", {"move": "chamas1"})
    async with bot.db.session(1) as db:
        state = await db.panel("luta", member.id)
        assert state["used"] == {"chama1": 3}
        assert state["pool"] == 60


@pytest.mark.parametrize("name", ["<@123>", "<@99999999999999999999>", "00000000000000000"])
async def test_pvp_recusa_id_invalido(bot, name):
    async with bot.db.session(1) as db:
        with pytest.raises(GameError, match="ID"):
            await bot.get_cog("Batalhas").add_member(
                db, {"fighters": {}}, {"name": name, "maximum": "100", "hp": ""}
            )


def test_gastar_o_ultimo_recurso_na_missao():
    human = start_fight(PLAYER | {"Fôlego": 10}, {config.HUMAN}, "oni8")
    take_turn(human, "tecnica", 10, {config.HUMAN}, "soco", dice=(9, 1, 1))
    assert human["pool"] == 0 and "Desmaio" in human["end"]
    oni = start_fight(PLAYER | {"Energia": 10}, {config.ONI}, "oni8")
    take_turn(oni, "tecnica", 10, {config.ONI}, "soco", dice=(9, 1, 1))
    assert oni["pool"] == 0 and not oni["end"]
    with pytest.raises(GameError, match="Descansar"):
        take_turn(oni, "atacar", 10, {config.ONI})
    take_turn(oni, "recuperar", 10, {config.ONI}, dice=(9, 1, 1))
    assert oni["pool"] == 10 and oni["turn"] == 3
    take_turn(oni, "atacar", 10, {config.ONI}, dice=(9, 1, 1))
    assert oni["turn"] == 4
