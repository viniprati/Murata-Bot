import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import pytest
from discord.ext import commands

import config
from cogs.batalhas.combat import take_turn, verify_move
from cogs.batalhas.views import BattleView, fight_embed
from cogs.missoes import bosses, fluxo, regras
from cogs.missoes.bosses import TABLES, hunt_action, reward
from cogs.missoes.fluxo import begin, buy_scroll, finish, verify_active
from cogs.missoes.regras import (
    HASHIRA,
    LOWER,
    MYTHICAL,
    NARRATOR,
    RANKS,
    UPPER,
    available,
    weekly_stages,
)
from cogs.missoes.treinos import group_start, train
from cogs.missoes.views import PAGES, Central
from game import BASIC_ROLLS, DEFAULTS, GameError
from utils import role_ids


def roles(member, *ids):
    member.roles = [Obj(id=r) for r in ids]


def click(member, msg=11):
    return Obj(
        user=member,
        guild_id=member.guild.id,
        channel_id=8,
        channel=Obj(id=8),
        message=Obj(id=msg),
        response=AsyncMock(),
    )


@pytest.fixture
def tester(member, monkeypatch):
    monkeypatch.setattr(config, "ALLOWED_GUILD_IDS", {1, config.TEST_GUILD_ID})
    member.guild.id = config.TEST_GUILD_ID
    roles(member)
    return member


async def prepare(db, user):
    await db.save(
        user, DEFAULTS | {"Vida": 1000, "Velocidade": 1000, "Energia": 500, "Fôlego": 500}
    )


@pytest.mark.parametrize("key", RANKS)
async def test_todas_as_rotas_e_finalizacoes(database, tester, key):
    channel = Obj(id=12)
    async with database.session(tester.guild.id) as db:
        await prepare(db, tester.id)
        state = await begin(db, tester, channel, key, 10)
        state["revision"] = 0
        assert state["resource"] == ("Energia" if RANKS[key]["oni"] else "Fôlego")
        for stage in range(len(state["quest"]["stages"])):
            assert state["quest"]["stage"] == stage
            assert not state["end"]
            await db.save_panel("luta", tester.id, 12, state)
            persisted = await db.panel("luta", tester.id, 12)
            assert persisted == state
            assert len(fight_embed(state, tester)) < 6000
            for _ in range(3):
                take_turn(state, "atacar", tester.id, set(), dice=(1, 1, 1))
                if not state["enemy_hp"]:
                    break
            view = BattleView(None, "luta", state)
            assert view.children[0].item.label == ("Devorar" if RANKS[key]["oni"] else "Decapitar")
            take_turn(state, "finalizar", tester.id, set())
            await finish(db, tester.id, state, now=10)
        assert (await db.progress(tester.id))["concluidas"] == 1
        assert len(await db.activities(tester.id)) == 1


async def test_mapa_e_permissoes_por_cargo(database, member):
    assert len(RANKS) == 18
    assert {k for k, r in RANKS.items() if not r["channel"]} == {
        "mizunoe",
        "kanoto",
        "tsuchinoto",
        "hinoto",
        "kinoto",
    }
    assert available({config.ONI, UPPER, LOWER}) == ["superior1", "superior2"]
    assert available({config.ONI, LOWER}) == ["inferior1", "inferior2"]
    assert available({config.HUMAN, HASHIRA}) == ["hashira1", "hashira2"]
    assert not available({HASHIRA})
    channel = Obj(id=1555697131120107585)
    async with database.session(1) as db:
        await prepare(db, member.id)
        for key, r in RANKS.items():
            roles(member, config.ONI if r["oni"] else config.HUMAN, int(r["role"]))
            if not r["channel"]:
                with pytest.raises(GameError, match="Falta o canal"):
                    await begin(db, member, channel, key)
                await db.bind_mission(key, channel.id)
            state = await begin(db, member, Obj(id=int(r["channel"] or channel.id)), key)
            assert state["quest"]["name"] == r["name"]
        roles(member, config.HUMAN, 1014637584049250376)
        with pytest.raises(GameError, match="cargo"):
            await begin(db, member, channel, "tsuchinoe")
        with pytest.raises(GameError, match="Vá para"):
            await begin(db, member, Obj(id=10), "kanoe")
        state = await begin(db, member, channel, "kanoe")
        with pytest.raises(GameError, match="canal original"):
            verify_active(db, state["quest"], member, 14)
        roles(member, config.HUMAN)
        with pytest.raises(GameError, match="cargo mudou"):
            verify_active(db, state["quest"], member, channel.id)


@pytest.mark.parametrize(
    "roll,scroll,race,key,wait",
    [(95, 0, config.HUMAN, "mizunoto", 1200), (96, 1, config.ONI, "oni1", 2400)],
)
async def test_marco_sorteio_e_intervalo(
    database, member, monkeypatch, roll, scroll, race, key, wait
):
    roles(member, race, int(RANKS[key]["role"]))
    monkeypatch.setattr(fluxo.random, "randint", lambda a, b: roll)
    channel = Obj(id=int(RANKS[key]["channel"]))
    uid = member.id
    async with database.session(1) as db:
        await prepare(db, uid)
        await db.save_progress(uid, (await db.progress(uid)) | {"concluidas": 24})
        state = await begin(db, member, channel, key, 1)
        state.update(enemy_hp=0)
        take_turn(state, "finalizar", uid, set())
        await finish(db, uid, state, now=100)
        data = await db.progress(uid)
        assert data["concluidas"] == 25 and data["pergaminhos"] == scroll
        assert data["rank_ate"] == 100 + wait
        p = await db.player(uid)
        assert p["Vida"] == p["Velocidade"] == 1050
        assert p["Energia" if race == config.ONI else "Fôlego"] == 550
        assert p["MarcaRoll"] == DEFAULTS["MarcaRoll"]
        for f in BASIC_ROLLS:
            assert p[f] == DEFAULTS[f] + (1 if f == "ProdRoll" else 2)
        with pytest.raises(GameError, match="repetir"):
            await begin(db, member, channel, key, 99 + wait)
        await begin(db, member, channel, key, 100 + wait)
    async with database.session(2) as db:
        assert not (await db.progress(uid))["concluidas"]


async def test_impede_duplicar_e_fraudar_com_luta_livre(bot, tester, invoke):
    uid = tester.id
    guild = tester.guild.id
    cog = bot.get_cog("Batalhas")
    await invoke("!missao mizunoto")
    async with bot.db.session(guild) as db:
        state = await db.panel("luta", uid)
        state["enemy_hp"] = 0
        await db.save_panel("luta", uid, 11, state)
    results = await asyncio.gather(
        *(cog.handle(click(tester), "luta", "finalizar", revision=0) for i in range(2)),
        return_exceptions=True,
    )
    assert sum(isinstance(r, GameError) for r in results) == 1
    await invoke("!luta oni1")
    async with bot.db.session(guild) as db:
        state = await db.panel("luta", uid)
        state["enemy_hp"] = 0
        await db.save_panel("luta", uid, 11, state)
    await cog.handle(click(tester), "luta", "finalizar", revision=0)
    async with bot.db.session(guild) as db:
        assert (await db.progress(uid))["concluidas"] == 1
        assert not await db.panel("luta", uid)
        assert len(await db.activities(uid)) == 1
        assert not await db.rows("SELECT * FROM etapas_missao")


async def test_semanal_level_escola_retomada_e_tokens(database, member, monkeypatch):
    uid = member.id
    roles(member, config.HUMAN, HASHIRA, 1014642555020906516, 1014647922102653008)
    channel = Obj(id=42, category=Obj(name="✨ Missão Semanal"))
    monkeypatch.setattr(regras, "weighted_choice", lambda items: items[-1])
    async with database.session(1) as db:
        await prepare(db, uid)
        with pytest.raises(GameError, match="nível 15"):
            await begin(db, member, channel, "semanal")
        await db.save_progress(uid, (await db.progress(uid)) | {"nivel": 15})
        with pytest.raises(GameError, match="categoria"):
            await begin(db, member, Obj(id=2), "semanal")
        state = await begin(db, member, channel, "semanal")
        assert "Sede" in state["quest"]["stages"][1]["effects"]
        take_turn(state, "tecnica", uid, role_ids(member), "agua1", dice=(1, 1, 1))
        assert state["quest"]["school"] == "agua"
        state.update(enemy_hp=0, revision=2)
        take_turn(state, "finalizar", uid, set())
        await finish(db, uid, state)
        assert not state["end"] and (await db.progress(uid))["tokens"] == 0
        await db.save_panel("luta", uid, 21, state)
    await database.close()
    await database.open()
    async with database.session(1) as db:
        assert await db.panel("luta", uid) == state
        with pytest.raises(GameError, match="escola"):
            verify_move(state, "chama1", uid, role_ids(member))
        state["enemy_hp"] = 0
        take_turn(state, "finalizar", uid, set())
        await finish(db, uid, state, now=100)
        await db.end_panel("luta", uid)
        data = await db.progress(uid)
        assert data["tokens"] == 4 + 10 + 2 and data["semanal_ate"] == 100 + 7 * 86400
        assert (await buy_scroll(db, uid))["tokens"] == 11
        assert (await db.progress(uid))["pergaminhos"] == 1
        with pytest.raises(GameError):
            await buy_scroll(db, 123)


def test_bonus_semanal(monkeypatch):
    monkeypatch.setattr(regras, "weighted_choice", lambda items: items[0])
    base = weekly_stages(True, set(), 0)
    boosted = weekly_stages(True, {UPPER, *MYTHICAL}, 3)
    for b, s in zip(base, boosted, strict=True):
        assert s["hp"] - b["hp"] == 175
    assert "Marca de nascença" in boosted[1]["effects"]


@pytest.mark.parametrize("command", ["!luta reset", "!missao abandonar", "fugir"])
async def test_fuga_penalidade(bot, tester, invoke, command):
    await invoke("!missao semanal-oni")
    if command == "fugir":
        await bot.get_cog("Batalhas").handle(click(tester), "luta", "fugir")
    else:
        await invoke(command)
    async with bot.db.session(tester.guild.id) as db:
        data = await db.progress(tester.id)
        stamp = (await db.activities(tester.id))[0][0]
        assert data["tokens"] == 0 and data["semanal_ate"] == stamp + 3 * 86400
        assert not await db.panel("luta", tester.id)


async def test_central_todas_as_paginas_e_inicio(bot, tester, invoke):
    for page in PAGES:
        view = Central(bot, tester, page)
        card = await view.show(tester)
        assert len(card) < 6000
        assert len(view.to_components()) <= 5
    view = (await invoke("!missões rank")).call_args.kwargs["view"]
    pick = view.children[0]
    assert len(pick.options) == 18
    inter = click(tester)
    inter.data = {"values": ["oni1"]}
    await pick.callback(inter)
    assert inter.response.edit_message.call_args.kwargs["embed"].fields[1].name == "Energia"
    async with bot.db.session(tester.guild.id) as db:
        assert (await db.panel("luta", tester.id, 11))["enemy"] == "slayer1"
    await invoke("!missao retomar")
    assert any(
        "Missões" in f.name for f in (await invoke("!status")).call_args.kwargs["embed"].fields
    )


async def test_treinos_tempo_atividade_grupo(database, member):
    uid = member.id
    partner = Obj(id=123, roles=[Obj(id=config.ONI)], guild=member.guild, bot=False)
    member.guild.get_member = lambda who: partner if who == 123 else member
    roles(member, config.HUMAN, 1014637833409024081)
    async with database.session(1) as db:
        await train(db, member, 1, "pesado", now=1)
        assert await db.interrupt_heavy(uid, 200)
        assert not await db.training(uid)
        await train(db, member, 1, "pesado", now=500)
        with pytest.raises(GameError, match="concluir"):
            await train(db, member, 1, "concluir", now=1099)
        with pytest.raises(GameError, match="canal"):
            await train(db, member, 2, "concluir", now=1100)
        with pytest.raises(GameError, match="testes"):
            await train(db, member, 1, "simular", now=1100)
        await train(db, member, 1, "concluir", now=1100)
        assert (await db.player(uid))["Vida"] == 20
        assert (await db.progress(uid))["pesado_ate"] == 1100 + 16 * 3600
        with pytest.raises(GameError, match="repetir"):
            await train(db, member, 1, "pesado", now=1200)
        await train(db, member, 1, "basico", 5, now=1200)
        await train(db, member, 1, "concluir", now=1200 + 5 * 3600)
        assert (await db.player(uid))["Vida"] == 30
        await group_start(db, [member, partner], 1, 2, now=20000)
        await train(db, partner, 1, "concluir", now=27200)
        assert (await db.player(uid))["Vida"] == 70
        assert (await db.player(123))["Energia"] == 40
        p = await db.player(123)
        assert sum(p[k] - DEFAULTS[k] for k in BASIC_ROLLS) == 2
        assert not await db.training(uid)
        assert not await db.training(123)


@pytest.mark.parametrize(
    "tier,credits,rolls,extra,cash,levels,kills",
    [
        (0, 2, 3, 50, 5000, 0, 0),
        (1, 4, 5, 0, 7500, 3, 0),
        (2, 6, 8, 75, 12500, 5, 1),
        (3, 10, 10, 150, 20000, 7, 1),
        (4, 15, 15, 250, 45000, 10, 1),
        (5, 25, 20, 300, 50000, 10, 2),
    ],
)
async def test_premios_das_seis_raridades(
    database, member, monkeypatch, tier, credits, rolls, extra, cash, levels, kills
):
    monkeypatch.setattr(bosses.random, "choice", lambda x: x[0])
    monkeypatch.setattr(bosses.random, "randint", lambda a, b: 10)
    boss = next(b for b in TABLES["cacar-boss-oni"] if b["tier"] == tier)
    async with database.session(1) as db:
        uid = member.id
        await reward(db, uid, True, boss, 2, 100)
        data = await db.progress(uid)
        assert data["corpos"] == credits and not data["concluidas"]
        assert data["nivel"] == levels and data["dinheiro"] == cash
        p = await db.player(uid)
        assert p["ProdRoll"] == 2 + rolls and p["Kills"] == kills and p["StatusExtra"] == extra
        assert len(await db.loot(uid)) == len(boss["drops"])
        if tier == 5:
            assert "Item à escolha" in (await db.activities(uid))[0][3]


async def test_boss_narrador_canal_nivel_pergaminho_e_recebimento(database, member, monkeypatch):
    narrator = Obj(id=123, guild=member.guild, roles=[Obj(id=NARRATOR)])
    channel = Obj(id=1555697349995659376)
    uid = member.id
    monkeypatch.setattr(bosses, "weighted_choice", lambda x: x[0])
    async with database.session(1, actor=narrator.id, command="boss") as db:
        with pytest.raises(GameError, match="narrador"):
            await hunt_action(db, member, channel, "invocar", members=[member])
        with pytest.raises(GameError, match="Vá para"):
            await hunt_action(db, narrator, Obj(id=1), "invocar", members=[member])
        with pytest.raises(GameError, match="Mizunoe"):
            await hunt_action(db, narrator, channel, "invocar", members=[member])
        roles(member, config.HUMAN, 873626326328803358)
        with pytest.raises(GameError, match="nível 20"):
            await hunt_action(db, narrator, channel, "invocar", members=[member])
        await db.save_progress(uid, (await db.progress(uid)) | {"nivel": 20})
        with pytest.raises(GameError, match="Pergaminho"):
            await hunt_action(db, narrator, channel, "invocar", members=[member])
        await db.save_progress(uid, (await db.progress(uid)) | {"pergaminhos": 2})
        await hunt_action(db, narrator, channel, "invocar", members=[member])
        await hunt_action(db, narrator, channel, "elevar", 1)
        assert (await db.progress(uid))["pergaminhos"] == 0
        with pytest.raises(GameError):
            await hunt_action(db, narrator, channel, "elevar", 2)
        await hunt_action(db, narrator, channel, "escolher", 1)
        await hunt_action(db, narrator, channel, "vencer")
        with pytest.raises(GameError):
            await hunt_action(db, narrator, channel, "vencer")
        assert (await db.progress(uid))["concluidas"] == 4
        assert not await db.hunting(uid)


async def test_fluxo_comandos_de_teste(bot, tester, invoke):
    uid = tester.id
    await invoke(f"!nivelmissao {tester.mention} 21")
    await invoke("!canalmissao kanoto")
    await invoke("!treino-pesado")
    await invoke("!treino simular")
    await invoke(f"!boss invocar {tester.mention}")
    await invoke("!boss escolher 1")
    await invoke("!boss vencer")
    await invoke("!missoes historico")
    async with bot.db.session(tester.guild.id) as db:
        assert (await db.progress(uid))["nivel"] >= 21
        assert (await db.player(uid))["Vida"] >= 10
        assert (await db.mission_channels())["kanoto"] == {8}
        assert not await db.hunting(uid)
        assert not await db.training(uid)
        assert len(await db.activities(uid)) == 3
        assert not await db.rows("PRAGMA foreign_key_check")
    await invoke(f"!resetar {tester.mention}")
    async with bot.db.session(tester.guild.id) as db:
        assert not (await db.progress(uid))["nivel"]
        assert not await db.loot(uid)


async def test_sem_acesso_e_sem_saldo_de_teste(invoke, member):
    with pytest.raises(commands.MissingPermissions):
        await invoke(f"!nivelmissao {member.mention} 25")
    with pytest.raises(commands.MissingPermissions):
        await invoke("!canalmissao oni1")
    with pytest.raises(commands.CommandInvokeError, match="narrador"):
        await invoke(f"!boss invocar {member.mention}")


async def test_falha_no_envio_libera_painel(bot, tester):
    send = AsyncMock(side_effect=RuntimeError("indisponível"))
    ctx = Obj(send=send, message=Obj(id=10))
    with pytest.raises(RuntimeError):
        await bot.get_cog("Batalhas").start_mission(tester, Obj(id=8), "oni1", ctx=ctx)
    async with bot.db.session(tester.guild.id) as db:
        assert not await db.panel("luta", tester.id)
        assert not await db.activities(tester.id)


async def test_banco_v5_com_uma_luta_aberta(tmp_path):
    import sqlite3
    from contextlib import closing

    from database import Database
    from database.migrate import MIGRATIONS

    path = tmp_path / "v5.sqlite3"
    with closing(sqlite3.connect(path)) as conn:
        for script in sorted(MIGRATIONS.glob("*.sql"))[:5]:
            conn.executescript(script.read_text())
        conn.executescript("""
        PRAGMA user_version=5;
        INSERT INTO servidores(id) VALUES (1);
        INSERT INTO batalhas VALUES (1,1,'pvp',88,42,3,0,0);
        """)
    db = Database(path)
    await db.open()
    try:
        async with db.session(1) as repo:
            assert (await repo.panel("pvp", 88))["turn"] == 3
            assert await repo.one("PRAGMA user_version") == (6,)
            assert not await repo.rows("PRAGMA foreign_key_check")
            assert await repo.one("PRAGMA integrity_check") == ("ok",)
            assert len(list(tmp_path.glob("*.antes-*.sqlite3"))) == 1
    finally:
        await db.close()


async def test_listener_pesado_ignora_comando_e_filtra_quem_treina(bot, tester, invoke):
    await invoke("!treino pesado")
    cog = bot.get_cog("Missoes")
    msg = Obj(author=tester, guild=tester.guild, channel=Obj(id=8), content="!treino pesado")
    await cog.on_message(msg)
    assert (tester.guild.id, tester.id) in cog.heavy
    msg.content = "uma mensagem durante o treino"
    await cog.on_message(msg)
    await cog.on_message(msg)
    async with bot.db.session(tester.guild.id) as db:
        assert not await db.training(tester.id)
        assert (await db.activities(tester.id))[0][2] == "Interrompido"
        assert not await db.character(123)
    logs = await invoke(f"!logmissoes {tester.mention}")
    assert "Interrompido" in logs.call_args.kwargs["embed"].fields[0].name


async def test_cancelamento_caça_e_canal_personalizado(bot, tester, invoke):
    await invoke("!canalmissao boss")
    async with bot.db.session(tester.guild.id) as db:
        assert len(regras.destinations("boss", await db.mission_channels(), db.id)) == 3
    await invoke("!canalmissao boss padrão")
    await invoke(f"!boss invocar {tester.mention}")
    with pytest.raises(commands.CommandInvokeError, match="caça"):
        await invoke("!missao mizunoto")
    await invoke("!boss cancelar")
    async with bot.db.session(tester.guild.id) as db:
        assert not await db.hunting(tester.id)
        assert not await db.mission_channels()
        assert not (await db.progress(tester.id))["concluidas"]


async def test_inimigos_especiais_e_diaria(database, tester):
    async with database.session(tester.guild.id) as db:
        state = await begin(db, tester, Obj(id=8), "kinoe")
        for _ in range(3):
            take_turn(state, "atacar", tester.id, set(), dice=(1, 1, 1))
        assert state["end"].startswith("⏳")
        await finish(db, tester.id, state)
        assert not (await db.progress(tester.id))["concluidas"]
        state = await begin(db, tester, Obj(id=8), "hinoe")
        with pytest.raises(GameError, match="Defesa comum"):
            take_turn(state, "defender", tester.id, set())
        state = await begin(db, tester, Obj(id=8), "diaria")
        state["enemy_hp"] = 0
        take_turn(state, "finalizar", tester.id, set())
        await finish(db, tester.id, state, now=12)
        data = await db.progress(tester.id)
        assert data["diaria_ate"] == 86412 and data["concluidas"] == 0


async def test_compra_um_unico_pergaminho_no_clique_duplo(bot, tester):
    uid = tester.id
    guild = tester.guild.id
    async with bot.db.session(guild) as db:
        await db.save_progress(uid, (await db.progress(uid)) | {"tokens": 10})
    view = Central(bot, tester, "loja")
    await view.show(tester)
    results = await asyncio.gather(
        *(view.navigate(click(tester), "comprar") for _ in range(2)), return_exceptions=True
    )
    assert sum(isinstance(r, GameError) for r in results) == 1
    async with bot.db.session(guild) as db:
        data = await db.progress(uid)
        assert data["pergaminhos"] == 1 and data["tokens"] == 5
