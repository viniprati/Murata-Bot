import asyncio
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

import pytest
from discord.ext import commands

import config
from cogs.batalhas.combat import add_fighter, start_fight, take_turn, update_pvp
from database import Database
from game import DEFAULTS, GameError, load_data

PLAYER = 123456789012345678
WATER = 1014642555020906516
AKAZA = 1014651158150783039
LEGACY = Path(__file__).parent / "fixtures" / "legado.sql"


async def test_encerramento_aguarda_transacao_e_reabertura_concorrente(database):
    async with database.session(1) as db:
        await db.save(PLAYER, {"Pontos": 42})
        closing = asyncio.create_task(database.close())
        await asyncio.sleep(0)
        assert not closing.done()
        await db.save(PLAYER, {"Pontos": 43})
    await closing
    with pytest.raises(RuntimeError, match="fechada"):
        async with database.session(1):
            pytest.fail("O banco já foi fechado.")
    await asyncio.gather(database.open(), database.open())
    async with database.session(1) as db:
        assert (await db.player(PLAYER))["Pontos"] == 43
        assert await db.one("PRAGMA integrity_check") == ("ok",)


def old_database(path):
    player = DEFAULTS | {
        "Vida": 400,
        "Fôlego": 150,
        "Velocidade": 50,
        "Pontos": 300,
        "ProdRoll": 0,
        "Cor": "#204c81",
        "Apa": "https://example.org/perfil.gif",
        "ApaHib": "https://example.org/b.gif",
        "UltimoRoll": load_data("rolls")["prodigio"][0],
        "Timeskip": 3,
    }
    mission = start_fight(player, {WATER}, "oni8")
    take_turn(mission, "tecnica", PLAYER, {WATER}, "agua1", dice=(2, 1, 1))
    mission["revision"] = 1
    pvp = {"turn": 2, "fighters": {}, "end": False, "limit": 7, "revision": 3}
    add_fighter(pvp, f"<@{PLAYER}>", "150", "144")
    add_fighter(pvp, "NPC", "100", "70")
    update_pvp(
        pvp,
        "habilidade",
        {"slot": "1", "name": "Água1", "uses": "4", "cooldown": "2", "active": "3"},
    )
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.executescript(LEGACY.read_text())
        conn.executemany(
            "INSERT INTO players VALUES(?,?,?)",
            [
                (1, PLAYER, json.dumps(player)),
                (2, PLAYER, json.dumps({"Pontos": 7, "ProdRoll": 1})),
            ],
        )
        conn.executemany(
            "INSERT INTO skills VALUES(?,?,?)", [(1, PLAYER, 3), (1, PLAYER, 19), (1, 20, 3)]
        )
        conn.execute("INSERT INTO limits VALUES(1,3,5)")
        conn.executemany(
            "INSERT INTO panels VALUES(?,?,?,?,?)",
            [(1, "luta", PLAYER, 4, json.dumps(mission)), (1, "pvp", 888, 5, json.dumps(pvp))],
        )
    return player, mission, pvp


async def test_migracao_automatica_e_reinicio(tmp_path):
    path = tmp_path / "murata.sqlite3"
    player, mission, pvp = old_database(path)
    for _ in range(2):
        database = Database(path)
        await database.open()
        try:
            async with database.session(1) as db:
                assert await db.player(PLAYER) == player
                assert await db.skills(PLAYER) == [3, 19]
                assert await db.skills(20) == [3]
                assert (await db.counts())[3] == (2, 5)
                assert await db.panel("luta", PLAYER, 4) == mission
                assert await db.panel("pvp", 888, 5) == pvp
                assert await db.transactions(PLAYER) == []
                assert await db.history(user=PLAYER) == []
                assert await db.rows("PRAGMA foreign_key_check") == []
                assert await db.one("PRAGMA integrity_check") == ("ok",)
                assert await db.one("PRAGMA journal_mode") == ("wal",)
                assert await db.one("PRAGMA foreign_keys") == (1,)
                assert await db.one("SELECT count(*) FROM personagens") == (3,)
                assert await db.one("SELECT count(*) FROM usuarios") == (2,)
                assert await db.one("SELECT count(*) FROM aparencias") == (2,)
                assert await db.one("SELECT count(*) FROM participantes_batalha") == (3,)
                assert await db.one("SELECT count(*) FROM usos_batalha") == (2,)
                assert not await db.rows(
                    "SELECT name FROM sqlite_master WHERE name IN ('players','skills','panels','limits')"
                )
            async with database.session(2) as db:
                assert (await db.player(PLAYER))["ProdRoll"] == 1
                assert await db.skills(PLAYER) == []
                assert await db.panel("pvp", 888) is None
        finally:
            await database.close()
    (backup,) = tmp_path.glob("murata.sqlite3.antes-*.sqlite3")
    with closing(sqlite3.connect(backup)) as conn:
        assert conn.execute("SELECT count(*) FROM players").fetchone() == (2,)
        assert conn.execute("PRAGMA user_version").fetchone() == (0,)


@pytest.mark.parametrize(
    "table,column,bad",
    [
        ("players", "data", '{"Vida":-1}'),
        ("players", "data", '{"novo_campo":1}'),
        ("panels", "state", "{"),
        ("skills", "skill", 999),
    ],
)
async def test_migracao_com_erro_preserva_original(tmp_path, table, column, bad):
    path = tmp_path / "murata.sqlite3"
    old_database(path)
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute(f"UPDATE {table} SET {column}=? WHERE rowid=2", (bad,))
    db = Database(path)
    with pytest.raises((GameError, ValueError, sqlite3.IntegrityError)):
        await db.open()
    assert db.conn is None
    with closing(sqlite3.connect(path)) as conn:
        assert conn.execute("PRAGMA user_version").fetchone() == (0,)
        assert conn.execute("SELECT count(*) FROM players").fetchone() == (2,)
        assert conn.execute("SELECT count(*) FROM panels").fetchone() == (2,)
        assert not conn.execute("SELECT 1 FROM sqlite_master WHERE name='personagens'").fetchone()


async def test_integridade_dos_vinculos(database):
    async with database.session(1) as db:
        src = await db.character(1, create=True)
        await db.change_skill(1, 6)
        await db.change_family(1, "Tomioka")
        await db.change_family(1, "Kamado")
        await db.change_family(2, "Kamado")
        await db.sync_roles(1, {WATER, AKAZA, config.VIP_ROLES["rui"], config.VIP_ROLES["murata"]})
        assert await db.affiliations(1) == {
            "respiracoes": ["agua"],
            "kekkijutsus": ["akaza"],
            "vips": ["murata", "rui"],
            "familias": ["Kamado", "Tomioka"],
        }
        await db.sync_roles(1, {1046456972326731846})
        assert (await db.affiliations(1))["respiracoes"] == []
        assert (await db.affiliations(1))["familias"] == ["Kamado", "Tomioka"]
        assert await db.one("SELECT count(*) FROM formas WHERE respiracao_id='agua'") == (11,)
        assert await db.one("SELECT count(*) FROM tecnicas WHERE kekkijutsu_id='akaza'") == (10,)
        assert await db.one("SELECT count(*) FROM itens") == (13,)
        assert len(await db.moves()) == 134
        with pytest.raises(sqlite3.IntegrityError):
            await db.conn.execute(
                "INSERT INTO personagem_habilidades(personagem_id,habilidade_id) VALUES (?,6)",
                (src,),
            )
        with pytest.raises(sqlite3.IntegrityError):
            await db.conn.execute(
                "INSERT INTO personagem_familias VALUES (?, 'inexistente')", (src,)
            )
        with pytest.raises(sqlite3.IntegrityError):
            await db.conn.execute(
                "UPDATE inventarios SET quantidade=-1 WHERE personagem_id=?", (src,)
            )
    async with database.session(2) as db:
        dest = await db.character(1, create=True)
        assert src != dest
        with pytest.raises(sqlite3.IntegrityError):
            await db.conn.execute(
                "INSERT INTO transacoes(servidor_id,origem_id,destino_id,item_id,quantidade,tipo) VALUES (2,?,?,'Timeskip',1,'doar')",
                (src, dest),
            )


async def test_transferencia_entre_conexoes_e_historico(database):
    other = Database(database.path)
    await other.open()
    try:
        results = await asyncio.gather(
            database.donate(1, 1, 2, "FamRoll", "all"),
            other.donate(1, 1, 3, "FamRoll", "all"),
            return_exceptions=True,
        )
    finally:
        await other.close()
    assert results.count(3) == 1
    async with database.session(1) as db:
        (tx,) = await db.transactions(1)
        assert tx[1:3] == ("doar", 1)
        assert tx[3] in (2, 3) and tx[4:] == ("FamRoll", 3)
        assert await db.transactions(tx[3]) == [tx]
        assert (await db.player(1))["FamRoll"] == 0
        assert (await db.player(tx[3]))["FamRoll"] == 6
        assert await db.one("SELECT count(*) FROM transacoes") == (1,)


async def test_auditoria_dos_comandos(invoke, member, bot):
    who = member.mention
    with pytest.raises(commands.MissingPermissions):
        await invoke(f"!logs {who}")
    member.guild_permissions.manage_nicknames = True
    member.guild_permissions.manage_messages = True
    await invoke(f"!setar {who} vida 100")
    await invoke(f"!setinv {who} ts 2")
    await invoke(f"!sethab {who} 2")
    await invoke("!sethabmax 2 4")
    await invoke(f"!setfamilia {who} Tomioka")
    await invoke("!usar ts")
    await invoke("!resp")
    member.roles.append(SimpleNamespace(id=WATER))
    reply = await invoke("!status")
    assert any("Tomioka" in f.value for f in reply.call_args.kwargs["embed"].fields)
    await invoke(f"!setfamilia {who} Tomioka remove")
    for command, expected in [
        ("historico", "100"),
        ("logs", "limite #2"),
        ("transações", "Timeskip"),
    ]:
        msg = await invoke(f"!{command} {who}")
        assert expected in msg.call_args.kwargs["embed"].description
    msg = await invoke(f"!historico {who} vida")
    desc = msg.call_args.kwargs["embed"].description
    assert "Vida" in desc and "Timeskip" not in desc
    async with bot.db.session(1) as db:
        (change,) = await db.history(user=member.id, field="Vida")
        assert change[1:] == (member.id, member.id, "setar", "Vida", "0", "100")
        assert len(await db.history(actor=member.id)) == 6
        assert [r[1] for r in await db.transactions(member.id)] == ["resp", "usar", "setinv"]
    async with bot.db.session(2) as db:
        assert await db.history(actor=member.id) == []
        assert await db.transactions(member.id) == []


async def test_rollback_dos_registros(invoke, member, bot):
    member.guild_permissions.manage_nicknames = True
    member.guild.get_role = lambda key: None
    with pytest.raises(commands.CommandInvokeError, match="Cargo"):
        await invoke(f"!setvip {member.mention} rui")
    async with bot.db.session(1) as db:
        assert await db.history(actor=member.id) == []
        assert await db.transactions(member.id) == []
        assert (await db.affiliations(member.id))["vips"] == []
        assert await db.character(member.id) is None


async def test_reset_em_lote_por_servidor(database):
    profile = DEFAULTS | {
        "Vida": 100,
        "PontosS": 50,
        "FamRoll": 0,
        "Timeskip": 2,
        "MarcaRoll": 6,
        "MarechiRoll": 7,
        "Apa": "https://example.org/me.gif",
        "UltimoRoll": load_data("rolls")["prodigio"][0],
    }
    for guild in (1, 2):
        async with database.session(guild, command="importacao") as db:
            await db.save(PLAYER, profile)
            await db.change_family(PLAYER, "Kamado")
            await db.change_skill(PLAYER, 3)
            await db.save_panel("luta", PLAYER, 5 + guild, {"turn": 1})
    async with database.admin(1, 77, "resetartudo") as db:
        await db.character(20, create=True)
        assert await db.reset_all() == 2
        assert await db.player(PLAYER) == DEFAULTS | {
            "MarcaRoll": 6,
            "MarechiRoll": 7,
            "Apa": profile["Apa"],
        }
        assert await db.skills(PLAYER) == [3]
        assert (await db.affiliations(PLAYER))["familias"] == ["Kamado"]
        assert await db.panel("luta", PLAYER) is None
        assert {row[2:] for row in await db.transactions(PLAYER)} == {
            (None, PLAYER, "FamRoll", 3),
            (PLAYER, None, "Timeskip", 2),
        }
        assert {row[4:] for row in await db.history(actor=77)} == {
            ("Vida", "100", "0"),
            ("PontosS", "50", "0"),
            ("FamRoll", "0", "3"),
            ("Timeskip", "2", "0"),
            ("fichas reiniciadas", None, "2"),
        }
        assert await db.history(user=20) == []
    async with database.session(2) as db:
        assert await db.player(PLAYER) == profile
        assert await db.panel("luta", PLAYER)
        assert await db.history(actor=77) == []
        assert await db.transactions(PLAYER) == []


async def test_doacao_cancelada_se_inventario_incompleto(database):
    async with database.session(1) as db:
        pid = await db.character(2, create=True)
        await db.conn.execute(
            "DELETE FROM inventarios WHERE personagem_id=? AND item_id='FamRoll'", (pid,)
        )
    with pytest.raises(GameError, match="incompleto"):
        await database.donate(1, 1, 2, "FamRoll", "all")
    async with database.session(1) as db:
        assert (await db.player(1))["FamRoll"] == 3
        assert not await db.transactions(1)


async def test_previa_nao_migra_banco_em_disco(tmp_path):
    path = tmp_path / "banco antigo.sqlite3"
    player, *_ = old_database(path)
    original = path.read_bytes()
    database = Database(path)
    await database.open(preview=True)
    try:
        async with database.session(1) as db:
            assert await db.player(PLAYER) == player
            assert await db.one("PRAGMA user_version") == (5,)
    finally:
        await database.close()
    assert path.read_bytes() == original
    assert list(tmp_path.iterdir()) == [path]
