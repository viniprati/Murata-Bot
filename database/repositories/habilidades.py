import config
from game import SKILLS, GameError, character_class

from .base import Repository

SUPERIOR_ONE = 1115075795141005374
BROKEN_CURSE = 1115071659863461949
# Humano/oni para as neutras. Oni comum/quebra para as demoníacas.
RACE_QUOTAS = {8, 25}
QUOTAS = {8: (7, 7), 25: (3, 3), 9: (3, 3), 10: (3, 3), 12: (4, 3), 13: (6, 2)}


class Habilidades(Repository):
    async def grouped_users(self):
        """Titulares existentes que podem precisar de classificação após a migração."""
        return [
            uid
            for (uid,) in await self.rows(
                """SELECT DISTINCT p.usuario_id FROM personagens p
               JOIN habilidades_efetivas h ON h.personagem_id=p.id
               WHERE p.servidor_id=? AND h.habilidade_id IN (8,9,10,11,12,13,14,25)""",
                self.id,
            )
        ]

    async def sync_skill_group(self, user, roles):
        superior = SUPERIOR_ONE in roles
        pid = await self.character(user, create=superior)
        if pid is None:
            return
        kind = character_class(roles)
        if self.id == config.TEST_GUILD_ID and kind is None:
            kind = config.HUMAN
        race = (
            "oni"
            if superior or BROKEN_CURSE in roles or kind in (config.ONI, config.MUZAN)
            else "humano"
            if kind in (config.HUMAN, config.STUDENT)
            else None
        )
        await self.conn.execute(
            """INSERT INTO grupos_habilidades VALUES (?,?,?,?) ON CONFLICT(personagem_id) DO UPDATE SET
               raca=excluded.raca, quebra=excluded.quebra, superior_um=excluded.superior_um
               WHERE raca IS NOT excluded.raca OR quebra!=excluded.quebra OR superior_um!=excluded.superior_um""",
            (pid, race, BROKEN_CURSE in roles, superior),
        )

    async def automatic_skills(self, user):
        return (
            (11, 14)
            if await self.one(
                "SELECT 1 FROM grupos_habilidades WHERE personagem_id=? AND superior_um=1",
                await self.character(user),
            )
            else ()
        )

    async def quota_usage(self):
        """Conta os mesmos grupos para consulta de vagas e atribuição de habilidades."""
        placeholders = ",".join("?" for _ in QUOTAS)
        rows = await self.rows(
            f"""SELECT h.habilidade_id, g.raca, g.quebra, count(*)
               FROM personagem_habilidades h
               JOIN personagens p ON p.id=h.personagem_id
               JOIN grupos_habilidades g ON g.personagem_id=p.id
               WHERE p.servidor_id=? AND h.habilidade_id IN ({placeholders})
               GROUP BY h.habilidade_id,g.raca,g.quebra""",
            self.id,
            *QUOTAS,
        )
        totals = {skill: [0, 0] for skill in QUOTAS}
        for skill, race, broken, count in rows:
            if skill in RACE_QUOTAS and race is None:
                continue
            index = int(race == "oni") if skill in RACE_QUOTAS else broken
            totals[skill][index] += count
        return totals

    async def check_quota(self, pid, skill):
        if skill not in QUOTAS:
            return
        group = await self.one(
            "SELECT raca,quebra FROM grupos_habilidades WHERE personagem_id=?", pid
        )
        if not group:
            return
        race, broken = group
        if skill in RACE_QUOTAS:
            if race is None:
                raise GameError("Confira o cargo de raça antes de ocupar uma vaga por raça.")
            group_name, index = race, int(race == "oni")
        else:
            if race != "oni" and not broken:
                raise GameError("Essa habilidade requer um cargo de oni ou de quebra da maldição.")
            group_name, index = ("quebra da maldição" if broken else "oni comum"), broken
        used = (await self.quota_usage())[skill][index]
        limit = QUOTAS[skill][index]
        if used >= limit:
            raise GameError(f"Sem vagas no grupo {group_name} ({used}/{limit}).")

    async def skill_snapshot(self, user, scope):
        if scope not in ("comuns", "extras", "todas"):
            raise GameError("Escolha `comuns`, `extras` ou `todas`.")
        pid = await self.character(user)
        ids = tuple(
            i
            for (i,) in await self.rows(
                "SELECT habilidade_id FROM personagem_habilidades WHERE personagem_id=? ORDER BY habilidade_id",
                pid,
            )
            if scope == "todas" or SKILLS[i]["extra"] == (scope == "extras")
        )
        revision = await self.one("SELECT revisao_habilidades FROM personagens WHERE id=?", pid)
        return revision, ids

    async def reset_skills(self, user, scope, snapshot):
        if snapshot != await self.skill_snapshot(user, scope):
            raise GameError("As habilidades mudaram. Confira a ficha e repita o comando.")
        ids = snapshot[1]
        if not ids:
            raise GameError("Não há habilidades registradas nessa seleção.")
        pid = await self.character(user)
        for skill in ids:
            await self.conn.execute(
                "DELETE FROM personagem_habilidades WHERE personagem_id=? AND habilidade_id=?",
                (pid, skill),
            )
            await self.audit(pid, f"habilidade #{skill}", 1, 0)
        await self.audit(pid, f"reset de habilidades ({scope})", len(ids), 0)

    async def skills(self, user):
        rows = await self.rows(
            "SELECT habilidade_id FROM habilidades_efetivas WHERE personagem_id=? ORDER BY habilidade_id",
            await self.character(user),
        )
        return [r[0] for r in rows]

    async def skill_owners(self, page):
        return await self.rows(
            """SELECT p.usuario_id,group_concat(ph.habilidade_id,', ')
               FROM personagens p JOIN habilidades_efetivas ph ON p.id=ph.personagem_id
               WHERE p.servidor_id=? GROUP BY p.usuario_id ORDER BY p.usuario_id LIMIT 10 OFFSET ?""",
            self.id,
            self.offset(page),
        )

    async def counts(self):
        rows = await self.rows(
            """WITH uso AS (
                  SELECT habilidade_id, count(*) AS n FROM habilidades_efetivas ph
                  JOIN personagens p ON p.id=ph.personagem_id
                  WHERE p.servidor_id=? GROUP BY habilidade_id
               )
               SELECT h.id,coalesce(uso.n,0),coalesce(l.maximo,CASE WHEN h.sem_limite=0 THEN h.limite_padrao END)
               FROM habilidades h LEFT JOIN uso ON uso.habilidade_id=h.id
               LEFT JOIN limites_habilidades l ON l.habilidade_id=h.id AND l.servidor_id=?""",
            self.id,
            self.id,
        )
        return {i: (n, limit) for i, n, limit in rows}

    async def set_limit(self, skill, maximum):
        counts = await self.counts()
        if skill not in counts or not 0 <= maximum <= 10**9:
            raise GameError("Use um ID de !hablist e um máximo inteiro de 0 a 1 bilhão.")
        used, old = counts[skill]
        if maximum < used:
            raise GameError(f"Já existem {used} usuários dessa habilidade.")
        await self.conn.execute(
            """INSERT INTO limites_habilidades VALUES (?,?,?)
               ON CONFLICT(servidor_id,habilidade_id) DO UPDATE SET maximo=excluded.maximo""",
            (self.id, skill, maximum),
        )
        await self.audit(None, f"limite #{skill}", old, maximum)

    async def reset_limits(self):
        counts = await self.counts()
        defaults = await self.rows(
            "SELECT id,CASE WHEN sem_limite=0 THEN limite_padrao END FROM habilidades"
        )
        for skill, limit in defaults:
            if limit is not None and counts[skill][0] > limit:
                raise GameError(f"O uso de #{skill} excede o padrão. Os limites foram mantidos.")
        await self.conn.execute("DELETE FROM limites_habilidades WHERE servidor_id=?", (self.id,))
        for skill, limit in defaults:
            if counts[skill][1] != limit:
                await self.audit(None, f"limite #{skill}", counts[skill][1], limit)
        await self.audit(None, "limites", None, "padrões restaurados")

    async def change_skill(self, user, skill, remove=False, *, roles=None):
        pid = await self.character(user, create=True)
        if roles is not None:
            await self.sync_skill_group(user, roles)
        automatic = await self.automatic_skills(user)
        if skill in automatic:
            raise GameError("Essa habilidade é concedida pelo cargo de Lua Superior 1.")
        counts = await self.counts()
        if skill not in counts:
            raise GameError("Habilidade desconhecida.")
        used, maximum = counts[skill]
        owned = dict(
            await self.rows(
                """SELECT h.id, h.extra FROM habilidades h JOIN habilidades_efetivas ph
               ON ph.habilidade_id=h.id WHERE ph.personagem_id=?""",
                pid,
            )
        )
        if remove:
            if skill not in owned:
                raise GameError("Esse membro não tem a habilidade.")
            await self.conn.execute(
                "DELETE FROM personagem_habilidades WHERE personagem_id=? AND habilidade_id=?",
                (pid, skill),
            )
        else:
            if skill in owned:
                raise GameError("Esse membro já tem a habilidade.")
            extra = (await self.one("SELECT extra FROM habilidades WHERE id=?", skill))[0]
            if not extra and sum(not e for i, e in owned.items() if i not in automatic) >= 3:
                raise GameError("Os três slots do membro já estão ocupados.")
            if maximum is not None and used >= maximum:
                raise GameError(f"Limite de usuários atingido ({used}/{maximum}).")
            await self.check_quota(pid, skill)
            await self.conn.execute(
                "INSERT INTO personagem_habilidades(personagem_id,habilidade_id) VALUES (?,?)",
                (pid, skill),
            )
        await self.audit(pid, f"habilidade #{skill}", int(remove), int(not remove))
        return used + (-1 if remove else 1), maximum
