"""Separa o canal de testes das fichas oficiais, inclusive para comandos globais."""

import config

from .apoiador import prepare_sandbox
from .connection import Database


class BotDatabase:
    def __init__(self, path):
        self.primary = Database(path)
        path = self.primary.path
        if str(path) != ":memory:":
            path = path.with_name(f"{path.name}.teste-{config.TEST_CHANNEL_ID}.sqlite3")
        self.sandbox = Database(path)

    async def open(self):
        await self.primary.open()
        if config.has_test_channel(config.NIGHT_VISION_ID):
            try:
                await self.sandbox.open()
                async with self.sandbox.session(config.NIGHT_VISION_ID) as db:
                    await prepare_sandbox(db)
            except BaseException:
                await self.sandbox.close()
                await self.primary.close()
                raise

    async def close(self):
        try:
            await self.sandbox.close()
        finally:
            await self.primary.close()

    def for_guild(self, guild):
        return self.sandbox if config.has_test_channel(guild) else self.primary

    def session(self, guild, **kwargs):
        return self.for_guild(guild).session(guild, **kwargs)

    def admin(self, guild, actor, command):
        return self.for_guild(guild).admin(guild, actor, command)

    async def donate(self, guild, sender, target, field, quantity):
        return await self.for_guild(guild).donate(guild, sender, target, field, quantity)

    async def heavy_trainings(self, now):
        # Ao reiniciar, ignore treinos de uma versão anterior do modo de jogo.
        active = {}
        for database in (self.primary, self.sandbox):
            if database.conn is None:
                continue
            rows = await database.conn.execute_fetchall(
                """SELECT p.servidor_id,p.usuario_id,t.inicio+600 FROM treinos t
                   JOIN personagens p ON p.id=t.personagem_id
                   WHERE modalidade='pesado' AND t.inicio+600>?""",
                (now,),
            )
            for guild, user, deadline in rows:
                if self.for_guild(guild) is database:
                    active[guild, user] = deadline
        return active
