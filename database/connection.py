import asyncio
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path

import aiosqlite

from .migrate import migrate
from .repositories import Guild


class Database:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = asyncio.Lock()
        self.conn = None

    async def open(self, *, preview=False):
        if self.conn is not None:
            return
        if sqlite3.sqlite_version_info < (3, 37):
            raise RuntimeError(
                f"O Murata exige SQLite 3.37 ou superior. Versão atual {sqlite3.sqlite_version}."
            )
        path = Path(":memory:") if preview else self.path
        if not preview:
            path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = await aiosqlite.connect(path, timeout=10)
        try:
            # A prévia do importador também simula as migrações, sem alterar o arquivo original.
            if preview and self.path.is_file():
                uri = self.path.resolve().as_uri() + "?mode=ro"
                async with aiosqlite.connect(uri, uri=True) as source:
                    await source.backup(self.conn)
            await self.conn.execute("PRAGMA foreign_keys=ON")
            await self.conn.execute_fetchall("PRAGMA journal_mode=WAL")
            await migrate(self.conn, path)
        except BaseException:
            await self.close()
            raise

    async def close(self):
        if self.conn:
            await self.conn.close()
            self.conn = None

    @asynccontextmanager
    async def session(self, guild, *, actor=None, command=None, admin=False):
        # Evita que corrotinas compartilhem a mesma transação.
        async with self._lock:
            try:
                await self.conn.execute("BEGIN IMMEDIATE")
                repo = Guild(self.conn, guild, actor=actor, command=command, admin=admin)
                await repo.prepare()
                yield repo
                await self.conn.commit()
            except BaseException:
                await self.conn.rollback()
                raise

    def admin(self, guild, actor, command):
        return self.session(guild, actor=actor, command=command, admin=True)

    async def donate(self, guild, sender, target, field, quantity):
        async with self.session(guild, actor=sender, command="doar") as db:
            return await db.transfer(sender, target, field, quantity)
