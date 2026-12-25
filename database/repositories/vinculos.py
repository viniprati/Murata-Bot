import config
from game import GameError, normalize

from .base import Repository

# Os identificadores SQL vêm desta lista fixa, nunca de argumentos do Discord.
LINKS = (
    ("respiracoes", "respiracao_id"),
    ("kekkijutsus", "kekkijutsu_id"),
    ("vips", "vip_id"),
)


class Vinculos(Repository):
    async def with_test_vips(self, user, roles):
        """Em teste os VIPs são locais, mesmo quando o membro tem o cargo real."""
        if not config.in_test_mode(self.id):
            return roles
        rows = await self.rows(
            """SELECT v.cargo_id FROM personagem_vips pv JOIN vips v ON v.id=pv.vip_id
               WHERE pv.personagem_id=?""",
            await self.character(user),
        )
        return roles.difference(config.VIP_ROLES.values()) | {role for (role,) in rows}

    async def sync_roles(self, user, roles, *, previous=(), update_vips=False):
        """Atualiza vínculos e benefícios locais sem alterar cargos do Discord."""
        await self.sync_equipment(user, roles, previous)
        await self.sync_skill_group(user, roles)
        pid = await self.character(user)
        for table, key in LINKS:
            if table == "vips" and config.in_test_mode(self.id) and not update_vips:
                continue
            expected = {
                name
                for name, role in await self.rows(f"SELECT id,cargo_id FROM {table}")
                if role in roles
            }
            if expected and pid is None:
                pid = await self.character(user, create=True)
            if pid is None:
                continue
            current = {
                r[0]
                for r in await self.rows(
                    f"SELECT {key} FROM personagem_{table} WHERE personagem_id=?", pid
                )
            }
            if current - expected:
                await self.conn.executemany(
                    f"DELETE FROM personagem_{table} WHERE personagem_id=? AND {key}=?",
                    [(pid, name) for name in current - expected],
                )
            if expected - current:
                await self.conn.executemany(
                    f"INSERT INTO personagem_{table}(personagem_id,{key}) VALUES (?,?)",
                    [(pid, name) for name in expected - current],
                )

    async def affiliations(self, user):
        pid = await self.character(user)
        result = {}
        for table, key in LINKS:
            rows = await self.rows(
                f"SELECT {key} FROM personagem_{table} WHERE personagem_id=? ORDER BY {key}", pid
            )
            result[table] = [row[0] for row in rows]
        rows = await self.rows(
            """SELECT f.nome FROM familias f JOIN personagem_familias pf ON f.id=pf.familia_id
               WHERE pf.personagem_id=? ORDER BY f.nome""",
            pid,
        )
        result["familias"] = [row[0] for row in rows]
        return result

    async def change_family(self, user, name, remove=False):
        key = normalize(name)
        family = await self.one("SELECT nome FROM familias WHERE id=?", key)
        if not family:
            raise GameError("Família desconhecida. Consulte `!familias`.")
        pid = await self.character(user, create=True)
        exists = await self.one(
            "SELECT 1 FROM personagem_familias WHERE personagem_id=? AND familia_id=?", pid, key
        )
        if remove:
            if not exists:
                raise GameError("O membro não tem essa família.")
            await self.conn.execute(
                "DELETE FROM personagem_familias WHERE personagem_id=? AND familia_id=?", (pid, key)
            )
        else:
            if exists:
                raise GameError("O membro já tem essa família.")
            await self.conn.execute("INSERT INTO personagem_familias VALUES (?,?)", (pid, key))
        await self.audit(pid, f"família {family[0]}", int(remove), int(not remove))
        return family[0]

    async def families(self):
        return [row[0] for row in await self.rows("SELECT nome FROM familias ORDER BY nome")]
