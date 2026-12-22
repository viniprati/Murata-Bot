from game import BASIC_ROLLS, DEFAULTS, INITIAL, ITEMS, STATS, GameError

from .inventario import Inventario

PICTURES = ("Apa", "ApaHib", "ApaOni", "ApaMu")
ROLL_KEYS = ("title", "description", "image", "color", "footer", "weight")
PROFILE_KEYS = {*DEFAULTS, *PICTURES, "Cor", "UltimoRoll"}
STAT_COLUMNS = dict(
    zip(
        STATS,
        ("vida", "velocidade", "folego", "energia", "pontos", "pontos_semanais", "kills", "sangue"),
        strict=True,
    )
)


class Personagens(Inventario):
    async def player(self, user):
        pid = await self.character(user)
        if pid is None:
            return DEFAULTS.copy()
        row = await self.one(
            f"""SELECT {",".join(STAT_COLUMNS.values())},cor
               FROM atributos JOIN personagens ON id=personagem_id WHERE id=?""",
            pid,
        )
        data = dict(zip(STATS, row[:-1], strict=True))
        if row[-1] is not None:
            data["Cor"] = row[-1]
        data.update(
            await self.rows("SELECT item_id,quantidade FROM inventarios WHERE personagem_id=?", pid)
        )
        data.update(await self.rows("SELECT classe,url FROM aparencias WHERE personagem_id=?", pid))
        last = await self.one(
            """SELECT titulo,descricao,imagem,cor,rodape,peso FROM ultimos_rolls
               WHERE personagem_id=?""",
            pid,
        )
        if last:
            data["UltimoRoll"] = {
                k: v for k, v in zip(ROLL_KEYS, last, strict=True) if v is not None
            }
        return data

    async def save(self, user, data):
        """Salva uma ficha completa mantendo os mesmos nomes da interface do jogo."""
        if unknown := data.keys() - PROFILE_KEYS:
            raise GameError(f"Campos de ficha desconhecidos — {sorted(unknown)}.")
        data = DEFAULTS | data
        for field in DEFAULTS:
            if type(data[field]) is not int or not 0 <= data[field] < 2**63:
                raise GameError(f"Valor inválido para {field}.")
        pid = await self.character(user, create=True)
        old = await self.player(user)
        if any(old[k] != data[k] for k in STATS):
            assignments = ", ".join(f"{col}=?" for col in STAT_COLUMNS.values())
            await self.conn.execute(
                f"UPDATE atributos SET {assignments} WHERE personagem_id=?",
                (*[data[k] for k in STATS], pid),
            )
            for key in STATS:
                if old[key] != data[key]:
                    await self.audit(pid, key, old[key], data[key])
        await self.update_inventory(pid, old, {key: data[key] for key in (*INITIAL, *ITEMS)})
        if old.get("Cor") != data.get("Cor"):
            await self.conn.execute(
                "UPDATE personagens SET cor=? WHERE id=?", (data.get("Cor"), pid)
            )
        for key in PICTURES:
            if old.get(key) == data.get(key):
                continue
            if key in data:
                await self.conn.execute(
                    """INSERT INTO aparencias VALUES (?,?,?)
                       ON CONFLICT(personagem_id,classe) DO UPDATE SET url=excluded.url""",
                    (pid, key, data[key]),
                )
            else:
                await self.conn.execute(
                    "DELETE FROM aparencias WHERE personagem_id=? AND classe=?", (pid, key)
                )
        if data.get("UltimoRoll") != old.get("UltimoRoll"):
            await self.conn.execute("DELETE FROM ultimos_rolls WHERE personagem_id=?", (pid,))
            if "UltimoRoll" in data:
                roll = data["UltimoRoll"]
                if not isinstance(roll, dict) or roll.keys() - set(ROLL_KEYS):
                    raise GameError("Campos desconhecidos no último roll.")
                await self.conn.execute(
                    "INSERT INTO ultimos_rolls VALUES (?,?,?,?,?,?,?)",
                    (pid, *(roll.get(key) for key in ROLL_KEYS)),
                )

    async def ranking(self):
        return await self.rows(
            """SELECT p.usuario_id,a.pontos FROM personagens p JOIN atributos a
               ON p.id=a.personagem_id WHERE p.servidor_id=? AND a.pontos>0
               ORDER BY a.pontos DESC,p.usuario_id LIMIT 10""",
            self.id,
        )

    async def reset_all(self):
        """Reinicia o servidor em lote, registrando as diferenças antes de alterar os saldos."""
        (count,) = await self.one("SELECT count(*) FROM personagens WHERE servidor_id=?", self.id)
        people = "SELECT id FROM personagens WHERE servidor_id=?"
        items = (*BASIC_ROLLS, *ITEMS)
        changed = f"""WHERE p.servidor_id=? AND i.item_id IN ({",".join("?" for _ in items)})
                   AND i.quantidade<>t.inicial"""
        balances = f"""FROM inventarios i JOIN personagens p ON i.personagem_id=p.id
                        JOIN itens t ON t.codigo=i.item_id {changed}"""
        if self.admin:
            log = """INSERT INTO logs_administrativos
                (servidor_id,administrador_id,personagem_id,comando,campo,anterior,novo)"""
            for field, column in STAT_COLUMNS.items():
                await self.conn.execute(
                    f"""{log} SELECT p.servidor_id,?,p.id,?,?,a.{column},0
                        FROM personagens p JOIN atributos a ON a.personagem_id=p.id
                        WHERE p.servidor_id=? AND a.{column}<>0""",
                    (self.actor, self.command, field, self.id),
                )
            await self.conn.execute(
                f"""{log} SELECT p.servidor_id,?,p.id,?,i.item_id,i.quantidade,t.inicial
                    {balances}""",
                (self.actor, self.command, self.id, *items),
            )
        await self.conn.execute(
            f"""INSERT INTO transacoes
                (servidor_id,origem_id,destino_id,item_id,quantidade,tipo,autor_id)
                SELECT p.servidor_id, CASE WHEN i.quantidade>t.inicial THEN p.id END,
                       CASE WHEN i.quantidade<t.inicial THEN p.id END,
                       i.item_id,abs(i.quantidade-t.inicial),?,? {balances}""",
            (self.command or "resetartudo", self.actor, self.id, *items),
        )
        await self.conn.execute(
            f"""UPDATE inventarios AS i SET quantidade=t.inicial FROM itens t, personagens p
                {changed} AND p.id=i.personagem_id AND t.codigo=i.item_id""",
            (self.id, *items),
        )
        assignments = ", ".join(f"{col}=0" for col in STAT_COLUMNS.values())
        await self.conn.execute(
            f"UPDATE atributos SET {assignments} WHERE personagem_id IN ({people})", (self.id,)
        )
        await self.conn.execute(
            f"DELETE FROM ultimos_rolls WHERE personagem_id IN ({people})", (self.id,)
        )
        await self.conn.execute("DELETE FROM batalhas WHERE servidor_id=?", (self.id,))
        await self.clear_activities()
        await self.audit(None, "fichas reiniciadas", None, count)
        return count
