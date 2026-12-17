from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord
import pytest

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
