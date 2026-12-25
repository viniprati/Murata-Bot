import sqlite3
from contextlib import closing
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from discord.ext import commands

import config
from database import Database
from database.migrate import MIGRATIONS
from database.repositories.habilidades import BROKEN_CURSE, SUPERIOR_ONE
from game import GameError, skill_id


def interaction(member):
    return SimpleNamespace(
        user=member, guild_id=member.guild.id, channel_id=8, response=AsyncMock()
    )


async def test_reset_permissoes_confirmacao_e_auditoria(bot, invoke, member):
    command = f"!resethab {member.mention} comuns"
    with pytest.raises(commands.MissingPermissions):
        await invoke(command)
    member.guild_permissions.manage_nicknames = True
    async with bot.db.session(1) as db:
        await db.save(member.id, {"Vida": 505})
        await db.change_skill(member.id, 1)
        await db.change_skill(member.id, 27)
        await db.change_equipment(member.id, "obanai", set())
        await db.set_mastery(member.id, "agua", 3)
    view = (await invoke(command)).call_args.kwargs["view"]
    event = interaction(member)
    event.user = SimpleNamespace(id=5)
    assert not await view.interaction_check(event)
    member.guild_permissions.manage_nicknames = False
    with pytest.raises(GameError, match="registrador"):
        await view.children[0].callback(interaction(member))
    member.guild_permissions.manage_nicknames = True
    async with bot.db.session(1) as db:
        assert await db.skills(member.id) == [1, 27]
        await db.change_skill(member.id, 1, True)
        await db.change_skill(member.id, 1)
    with pytest.raises(GameError, match="mudaram"):
        await view.children[0].callback(interaction(member))
    view = (await invoke(command)).call_args.kwargs["view"]
    await view.children[0].callback(interaction(member))
    async with bot.db.session(1) as db:
        assert await db.skills(member.id) == [27]
        assert (await db.counts())[1][0] == 0
        assert await db.masteries(member.id) == {"agua": 3}
        assert await db.equipment(member.id) == {"obanai": 0}
        assert (await db.player(member.id))["Vida"] == 505
        assert await db.one(
            "SELECT count(*) FROM logs_administrativos WHERE comando='resethab' AND administrador_id=?",
            member.id,
        ) == (2,)
    view = (await invoke(f"!resethab {member.mention} extras")).call_args.kwargs["view"]
    await view.children[1].callback(interaction(member))
    async with bot.db.session(1) as db:
        assert await db.skills(member.id) == [27]
    view = (await invoke(f"!resethab {member.mention}")).call_args.kwargs["view"]
    await view.children[0].callback(interaction(member))
    async with bot.db.session(1) as db:
        assert not await db.skills(member.id)


@pytest.mark.parametrize(
    "skill,first,limit,other",
    [
        (8, {config.HUMAN}, 7, {config.ONI}),
        (25, {config.ONI}, 3, {config.HUMAN}),
        (9, {config.ONI}, 3, {config.ONI, BROKEN_CURSE}),
        (10, {config.ONI, BROKEN_CURSE}, 3, {config.ONI}),
        (12, {config.ONI}, 4, {config.ONI, BROKEN_CURSE}),
        (13, {config.ONI, BROKEN_CURSE}, 2, {config.ONI}),
    ],
)
async def test_cotas_por_grupo_e_servidor(database, skill, first, limit, other):
    async with database.session(1) as db:
        for user in range(1, limit + 1):
            await db.change_skill(user, skill, roles=first)
        with pytest.raises(GameError, match="grupo"):
            await db.change_skill(20, skill, roles=first)
        await db.change_skill(20, skill, roles=other)
        await db.reset_skills(1, "todas", await db.skill_snapshot(1, "todas"))
        await db.change_skill(21, skill, roles=first)
    async with database.session(2) as db:
        assert (await db.change_skill(20, skill, roles=first))[0] == 1


async def test_superior_um_automaticas_e_limite_zero(database):
    assert skill_id("Presença Aterrorizante") == 14
    assert skill_id("Resistência a Venenos") == 31
    async with database.session(1) as db:
        await db.sync_roles(9, {config.ONI, SUPERIOR_ONE})
        for i in (1, 2, 3):
            await db.change_skill(9, i)
        assert await db.skills(9) == [1, 2, 3, 11, 14]
        assert (await db.counts())[11] == (1, 6)
        await db.reset_skills(9, "todas", await db.skill_snapshot(9, "todas"))
        assert await db.skills(9) == [11, 14]
        await db.sync_roles(9, {config.ONI})
        assert await db.skills(9) == []
        for i in (27, 29, 31):
            assert (await db.counts())[i] == (0, None)
        await db.set_limit(31, 0)
        with pytest.raises(GameError, match="Limite"):
            await db.change_skill(9, 31)
        await db.reset_limits()
        assert await db.change_skill(9, 31) == (1, None)


async def test_migracao_4_para_5_sem_apagar_titulares_ou_ajustes(tmp_path):
    path = tmp_path / "anterior.sqlite3"
    with closing(sqlite3.connect(path)) as conn, conn:
        for script in sorted(MIGRATIONS.glob("*.sql"))[:4]:
            conn.executescript(script.read_text(encoding="utf-8"))
        conn.executescript("""
        PRAGMA user_version=4;
        INSERT INTO servidores(id) VALUES (1);
        INSERT INTO habilidades VALUES (9,'Espírito de Luta','Oni',0,7),(27,'Ornamento Demoníaco','Oni',1,15),(29,'Sede de Sangue','Oni',1,20);
        INSERT INTO limites_habilidades VALUES (1,27,9);
        """)
        for i in range(1, 8):
            conn.execute("INSERT INTO usuarios(id) VALUES (?)", (i,))
            conn.execute("INSERT INTO personagens(servidor_id,usuario_id) VALUES (1,?)", (i,))
            conn.execute("INSERT INTO atributos(personagem_id,vida) VALUES (?,420)", (i,))
            conn.execute(
                "INSERT INTO personagem_habilidades(personagem_id,habilidade_id) VALUES (?,9)", (i,)
            )
    for _ in range(2):
        database = Database(path)
        await database.open()
        try:
            async with database.session(1) as db:
                counts = await db.counts()
                assert counts[9] == (7, 6) and counts[27] == (0, 9) and counts[29] == (0, 20)
                assert (await db.player(2))["Vida"] == 420
                assert await db.one("PRAGMA integrity_check") == ("ok",)
                assert not await db.rows("PRAGMA foreign_key_check")
                assert await db.one("PRAGMA user_version") == (6,)
        finally:
            await database.close()
    (backup,) = tmp_path.glob("*.antes-*.sqlite3")
    with closing(sqlite3.connect(backup)) as conn:
        assert conn.execute("PRAGMA user_version").fetchone() == (4,)


async def test_cota_inclui_titulares_antigos_disponiveis_no_servidor(bot, invoke, member):
    member.guild_permissions.manage_nicknames = True
    async with bot.db.session(1) as db:
        for uid in (10, 11, 12):
            await db.change_skill(uid, 25)

    def cached(uid):
        if uid == member.id:
            return member
        return SimpleNamespace(id=uid, roles=member.roles, guild=member.guild)

    member.guild.get_member = cached
    with pytest.raises(commands.CommandInvokeError, match="grupo"):
        await invoke(f"!sethab {member.mention} 25")
    card = (await invoke("!hablist neutra")).call_args.kwargs["embed"]
    assert (
        len(card.description) < 4096
        and "∞" in card.description
        and "Humanos **3/3** · Onis **0/3**" in card.description
    )
