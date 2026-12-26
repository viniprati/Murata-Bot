"""Progresso, histórico e etapas das batalhas no servidor da sessão."""

from .base import Repository

FIELDS = (
    "concluidas",
    "corpos",
    "tokens",
    "pergaminhos",
    "nivel",
    "dinheiro",
    "rank_ate",
    "semanal_ate",
    "diaria_ate",
    "pesado_ate",
    "basico_ate",
)
QUEST = ("category", "key", "name", "channel", "oni", "stage", "school")
STAGE = ("enemy", "name", "hp", "attack", "tokens", "effects")


class Missoes(Repository):
    async def progress(self, user):
        row = await self.one(
            f"SELECT {','.join(FIELDS)} FROM progresso_missoes WHERE personagem_id=?",
            await self.character(user),
        )
        return dict(zip(FIELDS, row or (0,) * len(FIELDS), strict=True))

    async def save_progress(self, user, data):
        pid = await self.character(user, create=True)
        changes = ",".join(f"{key}=excluded.{key}" for key in FIELDS)
        await self.conn.execute(
            f"""INSERT INTO progresso_missoes(personagem_id,{",".join(FIELDS)})
                VALUES (?,{",".join("?" for _ in FIELDS)})
                ON CONFLICT(personagem_id) DO UPDATE SET {changes}""",
            (pid, *(data[key] for key in FIELDS)),
        )

    async def record_activity(self, user, now, category, name, result, detail):
        await self.conn.execute(
            """INSERT INTO historico_missoes(personagem_id,momento,categoria,nome,resultado,detalhe,autor_id)
               VALUES (?,?,?,?,?,?,?)""",
            (
                await self.character(user, create=True),
                now,
                category,
                name,
                result,
                detail,
                self.actor,
            ),
        )

    async def activities(self, user, page=1):
        return await self.rows(
            """SELECT momento,nome,resultado,detalhe FROM historico_missoes
               WHERE personagem_id=? ORDER BY id DESC LIMIT 5 OFFSET ?""",
            await self.character(user),
            self.offset(page) // 2,
        )

    async def victories(self, user):
        rows = await self.rows(
            """SELECT categoria,nome,COUNT(*) FROM historico_missoes
               WHERE personagem_id=? AND resultado='Vitória'
               GROUP BY categoria,nome ORDER BY MAX(id) DESC""",
            await self.character(user),
        )
        return {(category, name): count for category, name, count in rows}

    async def weekly_contributions(self, since, until, limit):
        # Uma contribuição por rota e por personagem, mesmo em testes sem espera.
        return await self.rows(
            """SELECT p.usuario_id,h.categoria,h.nome FROM personagens p
               JOIN historico_missoes h ON h.personagem_id=p.id
               WHERE p.servidor_id=? AND h.momento>=? AND h.momento<?
                 AND h.resultado='Vitória' AND h.categoria IN ('rank','contrato')
               GROUP BY p.id,h.categoria,h.nome ORDER BY MIN(h.id) LIMIT ?""",
            self.id,
            since,
            until,
            limit,
        )

    async def mission_channels(self):
        channels = {}
        for key, channel in await self.rows(
            "SELECT chave,canal FROM canais_missoes WHERE servidor_id=?", self.id
        ):
            channels.setdefault(key, set()).add(channel)
        return channels

    async def restore_mission(self, key):
        await self.conn.execute(
            "DELETE FROM canais_missoes WHERE servidor_id=? AND chave=?", (self.id, key)
        )

    async def bind_mission(self, key, channel):
        if key != "boss":
            await self.restore_mission(key)
        await self.conn.execute(
            "INSERT OR IGNORE INTO canais_missoes VALUES (?,?,?)", (self.id, key, channel)
        )

    async def load_quest(self, bid):
        row = await self.one(
            "SELECT categoria,chave,nome,canal,oni,etapa,escola FROM expedicoes WHERE batalha_id=?",
            bid,
        )
        if not row:
            return None
        stages = await self.rows(
            "SELECT inimigo,nome,vida,dano,tokens,efeitos FROM etapas_missao WHERE batalha_id=? ORDER BY ordem",
            bid,
        )
        return dict(
            zip(QUEST, row, strict=True), stages=[dict(zip(STAGE, s, strict=True)) for s in stages]
        )

    async def save_quest(self, bid, quest):
        # Os sorteios e atributos ficam congelados no início da missão.
        cursor = await self.conn.execute(
            "INSERT INTO expedicoes VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(batalha_id) DO NOTHING",
            (bid, *(quest[k] for k in QUEST)),
        )
        if cursor.rowcount:
            await self.conn.executemany(
                "INSERT INTO etapas_missao VALUES (?,?,?,?,?,?,?,?)",
                [(bid, i, *(stage[k] for k in STAGE)) for i, stage in enumerate(quest["stages"])],
            )
        else:
            await self.conn.execute(
                "UPDATE expedicoes SET etapa=?,escola=? WHERE batalha_id=?",
                (quest["stage"], quest["school"], bid),
            )

    async def clear_activities(self, user=None):
        ids = "SELECT id FROM personagens WHERE servidor_id=?"
        args = (self.id,)
        if user is not None:
            ids += " AND usuario_id=?"
            args += (user,)
        await self.conn.execute(
            f"DELETE FROM cacas WHERE id IN (SELECT caca_id FROM equipe_caca WHERE personagem_id IN ({ids}))",
            args,
        )
        await self.conn.execute(
            f"DELETE FROM treinos WHERE grupo IN (SELECT grupo FROM treinos WHERE personagem_id IN ({ids}))",
            args,
        )
        for table in ("progresso_missoes", "treinos", "espolios"):
            await self.conn.execute(f"DELETE FROM {table} WHERE personagem_id IN ({ids})", args)

    async def training(self, user):
        return await self.one(
            "SELECT modalidade,canal,inicio,horas,grupo FROM treinos WHERE personagem_id=?",
            await self.character(user),
        )

    async def training_team(self, group):
        return [
            r[0]
            for r in await self.rows(
                """SELECT p.usuario_id FROM treinos t JOIN personagens p
                ON p.id=t.personagem_id WHERE p.servidor_id=? AND t.grupo=?""",
                self.id,
                group,
            )
        ]

    async def stop_training(self, user):
        await self.conn.execute(
            "DELETE FROM treinos WHERE personagem_id=?", (await self.character(user),)
        )

    async def interrupt_heavy(self, user, now):
        cursor = await self.conn.execute(
            """DELETE FROM treinos WHERE personagem_id=? AND modalidade='pesado'
                         AND inicio+600>?""",
            (await self.character(user), now),
        )
        if cursor.rowcount:
            await self.record_activity(
                user,
                now,
                "treino",
                "Pesado",
                "Interrompido",
                "Outra atividade nos primeiros 10 minutos.",
            )
        return bool(cursor.rowcount)

    async def hunt(self, channel):
        row = await self.one(
            """SELECT id,tabela,primeiro,segundo,escolha,elevado FROM cacas
                              WHERE servidor_id=? AND canal=?""",
            self.id,
            channel,
        )
        if not row:
            return None
        team = await self.rows(
            """SELECT p.usuario_id,e.oni FROM equipe_caca e
                    JOIN personagens p ON p.id=e.personagem_id
                    WHERE e.caca_id=? AND p.servidor_id=? ORDER BY posicao""",
            row[0],
            self.id,
        )
        return {
            "id": row[0],
            "table": row[1],
            "options": list(row[2:4]),
            "choice": row[4],
            "raised": row[5],
            "team": team,
        }

    async def hunting(self, user):
        return await self.one(
            """SELECT c.id,c.canal FROM equipe_caca e JOIN cacas c ON c.id=e.caca_id
               WHERE e.personagem_id=? AND c.servidor_id=?""",
            await self.character(user),
            self.id,
        )

    async def loot(self, user):
        return await self.rows(
            "SELECT nome,quantidade FROM espolios WHERE personagem_id=? ORDER BY nome",
            await self.character(user),
        )

    async def give_loot(self, user, item):
        await self.conn.execute(
            """INSERT INTO espolios VALUES (?,?,1)
            ON CONFLICT(personagem_id,nome) DO UPDATE SET quantidade=quantidade+1""",
            (await self.character(user, create=True), item),
        )
