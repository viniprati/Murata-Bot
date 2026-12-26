from copy import deepcopy
from types import SimpleNamespace as Obj

import pytest

import config
from cogs.batalhas import tatica as ai
from cogs.batalhas.chat import turn_text
from cogs.batalhas.combat import start_fight, take_turn
from cogs.missoes.catalogo import suggested_ranks
from cogs.missoes.fluxo import begin, finish
from cogs.missoes.regras import RANKS, available
from game import DEFAULTS, GameError
from utils import role_ids

GUILD = config.NIGHT_VISION_ID
CHANNEL = config.TEST_CHANNEL_ID


@pytest.fixture
def player(member, bot, monkeypatch):
    monkeypatch.setattr(config, "ALLOWED_GUILD_IDS", {GUILD})
    member.guild.id = GUILD
    return member


async def start(bot, player, route):
    async with bot.db.session(GUILD) as db:
        return await begin(db, player, Obj(id=CHANNEL), route)


def play(state, player, action, technique=None):
    take_turn(state, action, player.id, role_ids(player), technique, guild_id=GUILD)


@pytest.mark.parametrize(
    "action,expected",
    [
        ("desviar", ai.SWEEP),
        ("atacar", ai.BLOCK),
        ("defender", ai.BREAK),
    ],
)
async def test_npc_decide_antes_do_clique_e_aprende_com_o_passado(
    bot, player, monkeypatch, action, expected
):
    state = await start(bot, player, "hashira2")
    monkeypatch.setattr("random.randint", lambda *_: pytest.fail("A decisão não usa dado."))
    assert ai.plan(state, GUILD) == ai.STRIKE
    play(state, player, action)
    assert ai.plan(state, GUILD) == expected
    assert expected.tell.capitalize() in turn_text(state, player)
    before = deepcopy(state)
    with pytest.raises(GameError):
        play(state, player, "tecnica", "inexistente")
    assert state == before
    for reply in ("atacar", "desviar", "defender", "tecnica"):
        branch = deepcopy(state)
        play(branch, player, reply, "soco" if reply == "tecnica" else None)
        assert f"**{expected.name}**" in branch["log"]
        assert ai.plan(branch, GUILD) != expected


async def test_postura_e_contadores_sobrevivem_ao_retomar(bot, player, invoke):
    sent = await invoke(".missao kanoe", channel_id=CHANNEL)
    assert ai.STRIKE.advice in sent.call_args.args[0]
    sent = await invoke("!desviar", channel_id=CHANNEL, message_id=12)
    predicted = sent.call_args.args[0]
    assert ai.SWEEP.advice in predicted
    reopened = await invoke(".missao retomar", channel_id=CHANNEL, message_id=14)
    assert reopened.call_args.args[0] == predicted
    async with bot.db.session(GUILD) as db:
        state = await db.panel("luta", player.id)
        assert state["used"]["acao:desviar"] == 1
        assert ai.plan(state, GUILD) == ai.SWEEP
        life = state["hp"]
        play(state, player, "defender")
        assert state["hp"] == life and state["enemy_hp"] == 45


async def test_energia_baixa_tecnicas_e_reacao_do_inimigo(bot, player):
    state = await start(bot, player, "superior1")
    state.update(pool=10, resource="Energia")
    play(state, player, "tecnica", "soco")
    assert state["pool"] == 0 and ai.forecast(state) == {"recuperar": 1}
    assert ai.plan(state, GUILD) == ai.STRIKE
    assert "!descansar" in turn_text(state, player)
    play(state, player, "recuperar")
    assert state["pool"] > 0
    assert ai.exchange(ai.BLOCK, "perfurar", 50, 80) == (50, 0)
    assert ai.exchange(ai.EVADE, "rastrear", 50, 80) == (50, 0)
    assert ai.exchange(ai.BLOCK, "atacar", 50, 80, blocked=40) == (20, 40)
    assert ai.exchange(ai.EVADE, "atacar", 50, 80, dodged=30) == (15, 40)
    state = await start(bot, player, "hashira2")
    play(state, player, "tecnica", "chicote")
    assert ai.plan(state, GUILD) == ai.EVADE


@pytest.mark.parametrize("key", ["hinoe", "kinoto"])
async def test_finta_contra_desvios_repetidos_sem_defesa_comum(bot, player, key):
    state = await start(bot, player, key)
    for _ in range(6):
        stance = ai.plan(state, GUILD)
        assert stance != ai.SWEEP
        if stance == ai.FEINT:
            break
        play(state, player, "desviar")
    assert stance == ai.FEINT
    safe = deepcopy(state)
    play(safe, player, "atacar")
    assert safe["hp"] == state["hp"] and safe["enemy_hp"] < state["enemy_hp"]
    play(state, player, "desviar")
    assert state["hp"] < safe["hp"]


async def test_so_missoes_simples_no_canal_de_teste(bot, player, monkeypatch):
    state = await start(bot, player, "diaria")
    assert ai.plan(state, GUILD)
    assert ai.plan(state, 1) is None
    assert ai.plan(await start(bot, player, "semanal"), GUILD) is None
    assert ai.plan(start_fight(DEFAULTS, set(), "oni1", guild_id=GUILD), GUILD) is None
    monkeypatch.setattr(config, "EXCLUSIVE_CHANNELS", {})
    assert ai.plan(state, GUILD) is None


async def test_rotas_completaveis_sem_narrador_e_sem_transferir_memoria(bot, player):
    replies = {
        ai.BLOCK: "desviar",
        ai.EVADE: "desviar",
        ai.STRIKE: "desviar",
        ai.SWEEP: "defender",
        ai.BREAK: "desviar",
        ai.FEINT: "atacar",
        ai.RESCUE: "atacar",
    }
    async with bot.db.session(GUILD, actor=player.id) as db:
        await db.save(player.id, DEFAULTS | {"Vida": 1000, "Velocidade": 100})
        for key in RANKS:
            state = await begin(db, player, Obj(id=CHANNEL), key)
            for _ in range(50):
                stance = ai.plan(state, GUILD)
                if not state["enemy_hp"]:
                    assert stance is None
                    play(state, player, "finalizar")
                    await finish(db, player.id, state)
                    if state["end"]:
                        break
                    assert state["ready"] == state["used"] == {}
                else:
                    play(state, player, replies[stance])
            assert state["end"] == "🏆 Missão cumprida", key
        assert (await db.progress(player.id))["concluidas"] == len(RANKS)
        assert sum((await db.victories(player.id)).values()) == len(RANKS)


@pytest.mark.parametrize(
    "key,actual",
    [
        ("mizunoto", "mizunoe"),
        ("mizunoe", "mizunoto"),
        ("tsuchinoto", "tsuchinoe"),
        ("tsuchinoe", "tsuchinoto"),
    ],
)
async def test_recomenda_pelo_nome_atual_sem_alterar_permissoes(player, invoke, key, actual):
    player.roles.append(Obj(id=int(RANKS[key]["role"]), name="〘🗡️〙・" + RANKS[actual]["name"]))
    assert suggested_ranks(player) == [actual]
    assert available(role_ids(player)) == [key]
    card = (await invoke(".missao", channel_id=CHANNEL)).call_args.kwargs["embed"]
    assert RANKS[actual]["title"] in card.fields[-1].value
    player.guild.id = 1
    assert suggested_ranks(player) == [key]
