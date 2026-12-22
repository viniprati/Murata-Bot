import re

from game import GameError

from .base import Repository

MISSION_KEYS = (
    "enemy",
    "enemy_hp",
    "attack",
    "resource",
    "pool",
    "capacity",
    "recovery",
    "strength",
    "log",
)


class Batalhas(Repository):
    async def panel_message(self, kind, owner):
        row = await self.one(
            "SELECT mensagem_id FROM batalhas WHERE servidor_id=? AND tipo=? AND dono_id=?",
            self.id,
            kind,
            owner,
        )
        return row[0] if row else None

    async def replace_panel_message(self, kind, owner, previous, revision, message):
        cursor = await self.conn.execute(
            """UPDATE batalhas SET mensagem_id=?
               WHERE servidor_id=? AND tipo=? AND dono_id=? AND mensagem_id=? AND revisao=?""",
            (message, self.id, kind, owner, previous, revision),
        )
        return cursor.rowcount == 1

    async def moves(self):
        rows = await self.rows(
            """SELECT comando,dano,custo,recurso,usos,recarga,indefensavel,inevitavel
               FROM golpes_luta ORDER BY comando"""
        )
        keys = ("damage", "cost", "resource", "uses", "cooldown", "unblockable", "unavoidable")
        return {
            name: {k: v for k, v in zip(keys, data, strict=True) if v is not None}
            for name, *data in rows
        }

    async def panel(self, kind, owner, message=None):
        row = await self.one(
            """SELECT id,mensagem_id,turno,revisao,limite_turnos FROM batalhas
               WHERE servidor_id=? AND tipo=? AND dono_id=?""",
            self.id,
            kind,
            owner,
        )
        if message is not None and (not row or row[1] != message):
            raise GameError("Este painel foi encerrado ou substituído.")
        if not row:
            return None
        bid, _, turn, revision, limit = row
        state = {"turn": turn, "revision": revision}
        if kind == "luta":
            mission = await self.one(
                """SELECT inimigo,vida_inimigo,ataque,recurso,saldo,capacidade,recuperacao,forca,relato
                   FROM missoes WHERE batalha_id=?""",
                bid,
            )
            if not mission:
                return state
            state.update(zip(MISSION_KEYS, mission, strict=True))
            state.update(used={}, ready={}, end="")
            if quest := await self.load_quest(bid):
                state["quest"] = quest
            state["hp"], state["maximum"] = await self.one(
                "SELECT vida,vida_maxima FROM participantes_batalha WHERE batalha_id=? AND posicao=1",
                bid,
            )
        else:
            state.update(fighters={}, limit=limit, end=False)
            fighters = await self.rows(
                """SELECT b.posicao,b.npc,p.usuario_id,b.vida,b.vida_maxima
                   FROM participantes_batalha b LEFT JOIN personagens p ON p.id=b.personagem_id
                   WHERE b.batalha_id=? ORDER BY b.posicao""",
                bid,
            )
            for slot, npc, uid, hp, maximum in fighters:
                state["fighters"][str(slot)] = {
                    "name": npc or f"<@{uid}>",
                    "hp": hp,
                    "maximum": maximum,
                    "skills": {},
                }
        for slot, name, used, maximum, cd, active, ready in await self.rows(
            """SELECT posicao,nome,usados,maximo,recarga,ativo,disponivel_em FROM usos_batalha
               WHERE batalha_id=?""",
            bid,
        ):
            if kind == "luta":
                state["used"][name] = used
                if ready is not None:
                    state["ready"][name] = ready
            else:
                state["fighters"][str(slot)]["skills"][name] = {
                    "used": used,
                    "limit": maximum,
                    "cooldown": cd,
                    "active": active,
                }
        return state

    async def save_panel(self, kind, owner, message, state):
        if state.get("end"):
            await self.end_panel(kind, owner)
            return
        row = await self.one(
            """INSERT INTO batalhas(servidor_id,tipo,dono_id,mensagem_id,turno,revisao,limite_turnos)
               VALUES (?,?,?,?,?,?,?) ON CONFLICT(servidor_id,tipo,dono_id) DO UPDATE SET
               mensagem_id=excluded.mensagem_id,turno=excluded.turno,revisao=excluded.revisao,
               limite_turnos=excluded.limite_turnos RETURNING id""",
            self.id,
            kind,
            owner,
            message,
            state["turn"],
            state.get("revision", 0),
            state.get("limit"),
        )
        bid = row[0]
        # A mensagem permanece a mesma. Substituímos só os seis slots e seus contadores.
        await self.conn.execute("DELETE FROM participantes_batalha WHERE batalha_id=?", (bid,))
        if kind == "luta":
            await self.conn.execute("DELETE FROM missoes WHERE batalha_id=?", (bid,))
            if "enemy" not in state:
                if state.keys() - {"turn", "revision"}:
                    raise GameError("Dados incompletos da missão.")
                return
            await self.conn.execute(
                """INSERT INTO missoes(batalha_id,inimigo,vida_inimigo,ataque,recurso,saldo,
                   capacidade,recuperacao,forca,relato) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (bid, *(state[k] for k in MISSION_KEYS)),
            )
            await self._participant(bid, 1, owner, None, state)
            if "quest" in state:
                await self.save_quest(bid, state["quest"])
            uses = [
                (bid, 1, key, n, 0, 0, 0, state["ready"].get(key))
                for key, n in state["used"].items()
            ]
        else:
            uses = []
            for slot, fighter in state["fighters"].items():
                name = fighter["name"]
                member = re.fullmatch(r"<@!?(\d+)>", name)
                uid = int(member[1]) if member else None
                await self._participant(bid, int(slot), uid, None if member else name, fighter)
                for key, v in fighter["skills"].items():
                    uses.append(
                        (
                            bid,
                            int(slot),
                            key,
                            v["used"],
                            v["limit"],
                            v["cooldown"],
                            v["active"],
                            None,
                        )
                    )
        if uses:
            await self.conn.executemany(
                """INSERT INTO usos_batalha(batalha_id,posicao,nome,usados,maximo,recarga,ativo,disponivel_em)
                   VALUES (?,?,?,?,?,?,?,?)""",
                uses,
            )

    async def _participant(self, bid, slot, user, npc, fighter):
        pid = await self.character(user, create=True) if user is not None else None
        await self.conn.execute(
            """INSERT INTO participantes_batalha
               (servidor_id,batalha_id,posicao,personagem_id,npc,vida,vida_maxima)
               VALUES (?,?,?,?,?,?,?)""",
            (self.id, bid, slot, pid, npc, fighter["hp"], fighter["maximum"]),
        )

    async def end_panel(self, kind, owner, *, message=None):
        await self.conn.execute(
            """DELETE FROM batalhas WHERE servidor_id=? AND tipo=? AND dono_id=?
               AND (? IS NULL OR mensagem_id=?)""",
            (self.id, kind, owner, message, message),
        )
