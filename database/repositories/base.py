from game import GameError


class Repository:
    """A mesma conexão e transação atendem todos os repositórios da sessão."""

    def __init__(self, conn, guild, *, actor=None, command=None, admin=False):
        self.conn = conn
        self.id = guild
        self.actor = actor
        self.command = command
        self.admin = admin
        self._characters = {}

    async def rows(self, sql, *params):
        return await self.conn.execute_fetchall(sql, params)

    async def one(self, sql, *params):
        result = await self.rows(sql, *params)
        return result[0] if result else None

    async def prepare(self):
        await self.conn.execute("INSERT OR IGNORE INTO servidores(id) VALUES (?)", (self.id,))
        if self.actor is not None:
            await self.conn.execute("INSERT OR IGNORE INTO usuarios(id) VALUES (?)", (self.actor,))

    async def character(self, user, *, create=False):
        if user in self._characters:
            return self._characters[user]
        row = await self.one(
            "SELECT id FROM personagens WHERE servidor_id=? AND usuario_id=?", self.id, user
        )
        if row:
            pid = row[0]
        elif not create:
            return None
        else:
            await self.conn.execute("INSERT OR IGNORE INTO usuarios(id) VALUES (?)", (user,))
            cursor = await self.conn.execute(
                "INSERT INTO personagens(servidor_id,usuario_id) VALUES (?,?)", (self.id, user)
            )
            pid = cursor.lastrowid
            await self.conn.execute("INSERT INTO atributos(personagem_id) VALUES (?)", (pid,))
            await self.conn.execute(
                "INSERT INTO inventarios SELECT ?, codigo, inicial FROM itens", (pid,)
            )
        self._characters[user] = pid
        return pid

    async def audit(self, pid, field, before, after):
        if self.admin:
            await self.conn.execute(
                """INSERT INTO logs_administrativos
                   (servidor_id,administrador_id,personagem_id,comando,campo,anterior,novo)
                   VALUES (?,?,?,?,?,?,?)""",
                (self.id, self.actor, pid, self.command, field, before, after),
            )

    @staticmethod
    def offset(page):
        if not 1 <= page <= 10**9:
            raise GameError("Página inválida.")
        return (page - 1) * 10
