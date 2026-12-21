import config
from equipamentos import EQUIPMENT
from game import GameError, image_url
from maestrias import MASTERIES

from .base import Repository


class Fichas(Repository):
    async def profile(self, user):
        row = await self.one(
            "SELECT nome,idade,genero,historia,imagem,revisao FROM perfis WHERE personagem_id=?",
            await self.character(user),
        )
        return (
            dict(zip(("nome", "idade", "genero", "historia", "imagem", "revisao"), row))
            if row
            else None
        )

    async def save_profile(self, user, data, revision):
        if not data["nome"].strip():
            raise GameError("Preencha o nome do personagem.")
        if data["imagem"]:
            image_url(data["imagem"])
        current = await self.profile(user)
        if (current["revisao"] if current else 0) != revision:
            raise GameError("A ficha mudou. Abra `!editarficha` para ver a versão atual.")
        pid = await self.character(user, create=True)
        await self.conn.execute(
            """INSERT INTO perfis(personagem_id,nome,idade,genero,historia,imagem)
               VALUES (?,?,?,?,?,?) ON CONFLICT(personagem_id) DO UPDATE SET
               nome=excluded.nome, idade=excluded.idade, genero=excluded.genero,
               historia=excluded.historia, imagem=excluded.imagem, revisao=revisao+1""",
            (pid, data["nome"], data["idade"], data["genero"], data["historia"], data["imagem"]),
        )

    async def equipment(self, user):
        return dict(
            await self.rows(
                "SELECT item,equipado FROM personagem_equipamentos WHERE personagem_id=? ORDER BY item",
                await self.character(user),
            )
        )

    async def sync_equipment(self, user, roles, previous=()):
        pid = await self.character(user)
        for key, item in EQUIPMENT.items():
            if "role" not in item:
                continue
            role = int(item["role"])
            keep = item.get("permanent")
            if role in roles or (keep and role in previous):
                if pid is None:
                    pid = await self.character(user, create=True)
                await self.conn.execute(
                    """INSERT INTO personagem_equipamentos(personagem_id,item,origem) VALUES (?,?,?)
                       ON CONFLICT(personagem_id,item) DO UPDATE SET origem=excluded.origem
                       WHERE excluded.origem='permanente' AND origem!='permanente'""",
                    (pid, key, "permanente" if keep else "cargo"),
                )
            elif pid is not None and not keep:
                await self.conn.execute(
                    "DELETE FROM personagem_equipamentos WHERE personagem_id=? AND item=? AND origem='cargo'",
                    (pid, key),
                )

    async def change_equipment(self, user, key, roles, remove=False):
        await self.sync_equipment(user, roles)
        owned = await self.equipment(user)
        if remove:
            if key not in owned:
                raise GameError("O membro não possui esse item.")
            if int(EQUIPMENT[key].get("role", 0)) in roles:
                raise GameError("Remova antes o cargo que concede esse item.")
            pid = await self.character(user)
            await self.conn.execute(
                "DELETE FROM personagem_equipamentos WHERE personagem_id=? AND item=?", (pid, key)
            )
        else:
            if key in owned:
                raise GameError("O membro já possui esse item.")
            pid = await self.character(user, create=True)
            await self.conn.execute(
                "INSERT INTO personagem_equipamentos(personagem_id,item,origem) VALUES (?,?,'manual')",
                (pid, key),
            )
        await self.audit(pid, f"item {key}", int(remove), int(not remove))

    async def equip(self, user, key, roles):
        await self.sync_equipment(user, roles)
        owned = await self.equipment(user)
        if key is not None and key not in owned:
            raise GameError("Você ainda não possui esse item. Confira `!itens`.")
        pid = await self.character(user)
        await self.conn.execute(
            "UPDATE personagem_equipamentos SET equipado=0 WHERE personagem_id=? AND equipado=1",
            (pid,),
        )
        if key is not None:
            await self.conn.execute(
                "UPDATE personagem_equipamentos SET equipado=1 WHERE personagem_id=? AND item=?",
                (pid, key),
            )

    async def learned_roles(self, user, roles):
        """Um oni conserva as técnicas de leque e foices aprendidas pelo cargo."""
        if config.ONI not in roles and config.MUZAN not in roles:
            return roles
        learned = await self.rows(
            "SELECT item FROM personagem_equipamentos WHERE personagem_id=? AND origem='permanente'",
            await self.character(user),
        )
        return roles | {int(EQUIPMENT[key]["role"]) for (key,) in learned}

    async def masteries(self, user):
        return dict(
            await self.rows(
                "SELECT escola,nivel FROM personagem_maestrias WHERE personagem_id=? ORDER BY escola",
                await self.character(user),
            )
        )

    async def set_mastery(self, user, key, level):
        maximum = len(MASTERIES[key]["upgrades"])
        if not 0 <= level <= maximum:
            raise GameError(f"Escolha um nível de 1 a {maximum} ou use `remove`.")
        old = (await self.masteries(user)).get(key, 0)
        if old == level:
            raise GameError("A ficha já está nesse nível de maestria.")
        pid = await self.character(user, create=True)
        if level:
            await self.conn.execute(
                """INSERT INTO personagem_maestrias VALUES (?,?,?)
                   ON CONFLICT(personagem_id,escola) DO UPDATE SET nivel=excluded.nivel""",
                (pid, key, level),
            )
        else:
            await self.conn.execute(
                "DELETE FROM personagem_maestrias WHERE personagem_id=? AND escola=?", (pid, key)
            )
        await self.audit(pid, f"maestria {key}", old, level)
