"""Migrações atômicas. O formato anterior usava quatro tabelas sem user_version."""

import asyncio
import json
import logging
import sqlite3
from pathlib import Path
from tempfile import NamedTemporaryFile

from game import DEFAULTS

from .catalogos import populate
from .repositories import Guild

MIGRATIONS = Path(__file__).parent / "migrations"
LEGACY = {"players", "skills", "limits", "panels"}


def backup(path):
    # Outra conexão lê a última versão confirmada, inclusive páginas ainda no WAL.
    with NamedTemporaryFile(
        prefix=path.name + ".antes-", suffix=".sqlite3", dir=path.parent, delete=False
    ) as file:
        dest = Path(file.name)
    source = sqlite3.connect(path)
    target = sqlite3.connect(dest)
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()
    logging.getLogger(__name__).info("Backup antes da migração em %s", dest)


async def execute_sql(conn, path):
    # executescript faria um COMMIT implícito e quebraria a reversão da migração.
    statement = ""
    for line in path.read_text(encoding="utf-8").splitlines(keepends=True):
        statement += line
        if sqlite3.complete_statement(statement):
            await conn.execute(statement)
            statement = ""
    if statement.strip():
        raise ValueError(f"SQL incompleto em {path.name}")


async def convert_legacy(conn):
    async def session(guild):
        db = Guild(conn, guild, command="migracao")
        await db.prepare()
        return db

    async with conn.execute("SELECT guild,user,data FROM players") as cursor:
        async for guild, user, raw in cursor:
            db = await session(guild)
            data = json.loads(raw)
            await db.save(user, data)
            if await db.player(user) != DEFAULTS | data:
                raise ValueError(f"Falha ao conferir a ficha de {user} em {guild}.")

    async with conn.execute("SELECT guild,skill,maximum FROM limits") as cursor:
        async for guild, skill, maximum in cursor:
            db = await session(guild)
            await db.set_limit(skill, maximum)

    async with conn.execute("SELECT guild,user,skill FROM skills") as cursor:
        async for guild, user, skill in cursor:
            db = await session(guild)
            # Preserva vínculos já existentes, mesmo se o limite padrão mudou.
            pid = await db.character(user, create=True)
            await conn.execute(
                "INSERT INTO personagem_habilidades(personagem_id,habilidade_id) VALUES (?,?)",
                (pid, skill),
            )

    async with conn.execute("SELECT guild,kind,owner,message,state FROM panels") as cursor:
        async for guild, kind, owner, message, raw in cursor:
            db = await session(guild)
            state = json.loads(raw)
            state.setdefault("revision", 0)
            await db.save_panel(kind, owner, message, state)
            if await db.panel(kind, owner, message) != state:
                raise ValueError(f"Falha ao conferir o painel {message}.")

    for table in sorted(LEGACY):
        await conn.execute(f"DROP TABLE {table}")


async def migrate(conn, path):
    scripts = sorted(MIGRATIONS.glob("[0-9]*.sql"))
    await conn.execute("BEGIN IMMEDIATE")
    try:
        version = (await conn.execute_fetchall("PRAGMA user_version"))[0][0]
        if version > len(scripts):
            raise RuntimeError(f"Versão {version} do banco é mais nova que a do Murata.")
        tables = {
            row[0]
            for row in await conn.execute_fetchall(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        }
        legacy = bool(tables & LEGACY)
        if version == 0 and tables and tables != LEGACY:
            raise RuntimeError("Formato de banco desconhecido. Confira DATABASE_PATH.")
        if legacy and version:
            raise RuntimeError("Foram encontradas tabelas de versões incompatíveis.")
        if tables and version < len(scripts) and str(path) != ":memory:":
            await asyncio.to_thread(backup, path)
        for number, script in enumerate(scripts, 1):
            if int(script.name.split("_")[0]) != number:
                raise RuntimeError(f"Sequência inválida de migrações em {script.name}.")
            if number > version:
                await execute_sql(conn, script)
                await conn.execute(f"PRAGMA user_version={number}")
        await populate(conn)
        if legacy:
            await convert_legacy(conn)
        if await conn.execute_fetchall("PRAGMA foreign_key_check"):
            raise RuntimeError("O banco contém referências inválidas.")
        await conn.commit()
    except BaseException:
        await conn.rollback()
        raise
