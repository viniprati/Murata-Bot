from game import GameError

from .base import Repository


class Habilidades(Repository):
    async def skills(self, user):
        rows = await self.rows(
            "SELECT habilidade_id FROM personagem_habilidades WHERE personagem_id=? ORDER BY habilidade_id",
            await self.character(user),
        )
        return [r[0] for r in rows]

    async def skill_owners(self, page):
        return await self.rows(
            """SELECT p.usuario_id,group_concat(ph.habilidade_id,', ')
               FROM personagens p JOIN personagem_habilidades ph ON p.id=ph.personagem_id
               WHERE p.servidor_id=? GROUP BY p.usuario_id ORDER BY p.usuario_id LIMIT 10 OFFSET ?""",
            self.id,
            self.offset(page),
        )

    async def counts(self):
        rows = await self.rows(
            """WITH uso AS (
                  SELECT habilidade_id, count(*) AS n FROM personagem_habilidades ph
                  JOIN personagens p ON p.id=ph.personagem_id
                  WHERE p.servidor_id=? GROUP BY habilidade_id
               )
               SELECT h.id,coalesce(uso.n,0),coalesce(l.maximo,h.limite_padrao)
               FROM habilidades h LEFT JOIN uso ON uso.habilidade_id=h.id
               LEFT JOIN limites_habilidades l ON l.habilidade_id=h.id AND l.servidor_id=?""",
            self.id,
            self.id,
        )
        return {i: (n, limit) for i, n, limit in rows}

    async def set_limit(self, skill, maximum):
        counts = await self.counts()
        if skill not in counts or not 0 <= maximum <= 10**9:
            raise GameError("Use um ID de 1 a 30 e um máximo inteiro de 0 a 1 bilhão.")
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
        defaults = await self.rows("SELECT id,limite_padrao FROM habilidades")
        for skill, limit in defaults:
            if counts[skill][0] > limit:
                raise GameError(f"O uso de #{skill} excede o padrão. Os limites foram mantidos.")
        await self.conn.execute("DELETE FROM limites_habilidades WHERE servidor_id=?", (self.id,))
        for skill, limit in defaults:
            if counts[skill][1] != limit:
                await self.audit(None, f"limite #{skill}", counts[skill][1], limit)
        await self.audit(None, "limites", None, "padrões restaurados")

    async def change_skill(self, user, skill, remove=False):
        counts = await self.counts()
        if skill not in counts:
            raise GameError("Habilidade desconhecida.")
        used, maximum = counts[skill]
        pid = await self.character(user, create=True)
        owned = dict(
            await self.rows(
                """SELECT h.id, h.extra FROM habilidades h JOIN personagem_habilidades ph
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
            if not extra and sum(not e for e in owned.values()) >= 3:
                raise GameError("Os três slots do membro já estão ocupados.")
            if used >= maximum:
                raise GameError(f"Limite de usuários atingido ({used}/{maximum}).")
            await self.conn.execute(
                "INSERT INTO personagem_habilidades(personagem_id,habilidade_id) VALUES (?,?)",
                (pid, skill),
            )
        await self.audit(pid, f"habilidade #{skill}", int(remove), int(not remove))
        return used + (-1 if remove else 1), maximum
