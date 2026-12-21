from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from discord.ext import commands

from cogs.batalhas.combat import MOVES, start_fight, take_turn
from cogs.tecnicas.catalog import check_access, resolve_technique
from game import DEFAULTS, STATUS_ROLES, GameError
from maestrias import ATTACKS, MASTERIES, mastery_id, upgraded_moves

WATER = 1014642555020906516


async def test_guias_de_maestria(invoke):
    assert len(MASTERIES) == 26 and sum(len(d["upgrades"]) for d in MASTERIES.values()) == 153
    assert ATTACKS.keys() <= MOVES.keys()
    for command in ("!maestrias", *(f"!maestria {key}" for key in MASTERIES)):
        card = (await invoke(command)).call_args.kwargs["embed"]
        assert len(card.description) <= 4096 and len(card) <= 6000
        assert all(len(f.value) <= 1024 for f in card.fields)
    assert mastery_id("Douma") == "doma"
    assert mastery_id("Água") == "agua"
    assert mastery_id("Lua Superior 1") == "lua-superior"
    assert len(MASTERIES["lua-hashira"]["upgrades"]) == 5
    with pytest.raises(GameError, match="lua-hashira"):
        mastery_id("lua")


async def test_registro_de_maestria_tecnica_e_luta(bot, invoke, member, monkeypatch):
    command = f"!setmaestria {member.mention} água "
    with pytest.raises(commands.MissingPermissions):
        await invoke(command + "2")
    member.guild_permissions.manage_nicknames = True
    member.roles.append(SimpleNamespace(id=WATER))
    for invalid in ("0", "9", "-1", "x"):
        with pytest.raises(commands.CommandInvokeError):
            await invoke(command + invalid)
    await invoke(command + "2")
    sent = await invoke("-agua2")
    sent.assert_awaited_once()
    assert "Água 2" in sent.call_args.kwargs["embed"].description
    result = (await invoke("!habilidades")).call_args.kwargs["embed"]
    assert any("Água · 2/7" in f.value for f in result.fields)
    await invoke(f"!setar {member.mention} all 200")
    await invoke("!luta oni8")
    event = SimpleNamespace(
        user=member, guild_id=1, channel_id=8, message=SimpleNamespace(id=11), response=AsyncMock()
    )
    monkeypatch.setattr("cogs.batalhas.combat.random.randint", lambda *args: 7)
    await bot.get_cog("Batalhas").handle(event, "luta", "tecnica", {"move": "agua2"})
    async with bot.db.session(1) as db:
        state = await db.panel("luta", member.id)
        assert state["enemy_hp"] == 375 - 60
    await invoke(command + "remove")
    async with bot.db.session(1) as db:
        assert await db.masteries(member.id) == {}
        assert await db.one(
            "SELECT count(*) FROM logs_administrativos WHERE comando='setmaestria'"
        ) == (2,)


def test_efeitos_por_nivel_e_posto_nao_modificam_o_catalogo():
    levels = {"agua": 2, "sol": 2, "akaza": 3, "flor": 2, "vento": 6}
    moves = upgraded_moves(MOVES, levels, set(), 1)
    assert moves["agua3"]["damage"] == 45 and moves["agua2"]["damage"] == 60
    assert moves["akaza3"]["uses"] == 4 and MOVES["akaza3"]["uses"] == 3
    assert moves["sol2"]["cost"] == 175 and moves["sol2"]["damage"] == 60
    assert moves["flor2"]["cooldown"] == 4
    assert "dodged_percent" not in moves["vento9"]
    assert upgraded_moves(MOVES, levels, {1115067672841961502}, 1)["vento9"]["dodged_percent"] == 85
    player = DEFAULTS | {"Vida": 300, "Velocidade": 10, "Fôlego": 150}
    roles = {WATER, int(STATUS_ROLES["forca"][-1])}
    state = start_fight(player, roles, "oni8")
    take_turn(state, "atacar", 123, roles, dice=(1, 1, 1))
    assert state["enemy_hp"] == 375 - 40
    take_turn(
        state,
        "tecnica",
        123,
        roles,
        "agua3",
        moves=upgraded_moves(MOVES, {"agua": 3}, roles, 1),
        dice=(7, 8, 1),
    )
    assert state["enemy_hp"] == 375 - 40 - 50


@pytest.mark.parametrize(
    "name,roles",
    [
        ("inseto4", {1014645129673457724, 1014643570747117620}),
        *((f"lua{i}", {1014649065859993661, 1053340029822455909}) for i in range(6, 12)),
        ("fera7", {1014721009171050496}),
        ("sol13", {1014649135997132922, 1115082204888956939}),
        ("agatsuma", {1014644686134181898, 1014723187231170641}),
        ("rui8", {1014650739064328223, 1083109410240479313}),
        ("fios-vermelho", {1014650739064328223}),
        ("daki7", {1014652153735938140, 1115076689060438016}),
        ("gyotaro6", {1014652178255843428, 1115076689060438016}),
        *(
            (s, {1014649625707298847})
            for s in ("clones", "zohakuten", "urami", *(f"hatengu{i}" for i in range(1, 10)))
        ),
        ("dragao", {1014649625707298847, 1115076403273146368}),
        ("buddha", {1014651149183357020}),
        *((f"nichirin-carne{i}", {1053340029822455909}) for i in range(1, 4)),
        *((f"kendo{i}", {1518739275997511770}) for i in range(1, 4)),
        ("despertar-sede-de-sangue", {1014637213771902986}),
        ("sede-de-sangue", {1014637213771902986}),
        ("defesa-rapida1", {1115073538148274198}),
        ("agatsuma2", {1115067674108624976}),
        ("peixe", {1115076542394019943}),
    ],
)
def test_cargos_necessarios(name, roles):
    entry = resolve_technique(name)
    check_access(entry, 10, roles)
    for role in roles:
        with pytest.raises(GameError):
            check_access(entry, 10, roles - {role})


async def test_mostra_apenas_aprimoramentos_do_golpe(invoke, member):
    member.guild_permissions.manage_nicknames = True
    member.roles.append(SimpleNamespace(id=WATER))
    await invoke(f"!setmaestria {member.mention} agua 6")
    sent = await invoke("-agua2")
    description = sent.call_args.kwargs["embed"].description
    assert "Água 2" in description and "Água 3" not in description
    assert (await invoke("-agua8")).call_args.kwargs["embed"] is None


def test_tecnicas_mencionadas_nos_aprimoramentos():
    from cogs.tecnicas.catalog import TECHNIQUES
    from maestrias import BY_COMMAND, technique_schools

    assert BY_COMMAND.keys() - TECHNIQUES.keys() == {"arma-sombra3"}
    for command, schools in BY_COMMAND.items():
        assert schools <= set(technique_schools(command))
