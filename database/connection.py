import asyncio
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path

import aiosqlite

from game import GameError

from .migrate import migrate
from .repositories import Guild


class Database:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = asyncio.Lock()
        self.conn = None

    async def open(self, *, preview=False):
        async with self._lock:
            if self.conn is None:
                self.conn = await self._connect(preview)

    async def _connect(self, preview):
        if sqlite3.sqlite_version_info < (3, 37):
            raise RuntimeError(
                f"O Murata exige SQLite 3.37 ou superior. Versão atual {sqlite3.sqlite_version}."
            )
        path = Path(":memory:") if preview else self.path
        if not preview:
            path.parent.mkdir(parents=True, exist_ok=True)
        conn = await aiosqlite.connect(path, timeout=10)
        try:
            # A prévia do importador também simula as migrações, sem alterar o arquivo original.
            if preview and self.path.is_file():
                uri = self.path.resolve().as_uri() + "?mode=ro"
                async with aiosqlite.connect(uri, uri=True) as source:
                    await source.backup(conn)
            await conn.execute("PRAGMA foreign_keys=ON")
            await conn.execute_fetchall("PRAGMA journal_mode=WAL")
            await migrate(conn, path)
            return conn
        except BaseException:
            await conn.close()
            raise

    async def close(self):
        async with self._lock:
            if self.conn is not None:
                await self.conn.close()
                self.conn = None

    @asynccontextmanager
    async def session(self, guild, *, actor=None, command=None, admin=False, wait_timeout=None):
        # Evita que corrotinas compartilhem a mesma transação.
        try:
            async with asyncio.timeout(wait_timeout):
                await self._lock.acquire()
        except TimeoutError as error:
            raise GameError("O banco está ocupado. Tente de novo em instantes.") from error
        try:
            if self.conn is None:
                raise RuntimeError("A conexão com o banco está fechada.")
            try:
                await self.conn.execute("BEGIN IMMEDIATE")
                repo = Guild(self.conn, guild, actor=actor, command=command, admin=admin)
                await repo.prepare()
                yield repo
                await self.conn.commit()
            except BaseException:
                await self.conn.rollback()
                raise
        finally:
            self._lock.release()

    def admin(self, guild, actor, command):
        return self.session(guild, actor=actor, command=command, admin=True)

    async def donate(self, guild, sender, target, field, quantity):
        async with self.session(guild, actor=sender, command="doar") as db:
            return await db.transfer(sender, target, field, quantity)
