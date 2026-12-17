from .base import Repository


class Historico(Repository):
    async def transactions(self, user, page=1):
        pid = await self.character(user)
        return await self.rows(
            """SELECT t.criado_em,t.tipo,o.usuario_id,d.usuario_id,t.item_id,t.quantidade
               FROM transacoes t
               LEFT JOIN personagens o ON t.origem_id=o.id
               LEFT JOIN personagens d ON t.destino_id=d.id
               WHERE t.servidor_id=? AND (t.origem_id=? OR t.destino_id=?)
               ORDER BY t.id DESC LIMIT 10 OFFSET ?""",
            self.id,
            pid,
            pid,
            self.offset(page),
        )

    async def history(self, *, user=None, actor=None, field=None, page=1):
        query = """SELECT l.criado_em,l.administrador_id,p.usuario_id,l.comando,l.campo,l.anterior,l.novo
                 FROM logs_administrativos l LEFT JOIN personagens p ON p.id=l.personagem_id
                 WHERE l.servidor_id=?"""
        params = [self.id]
        if user is not None:
            query += " AND l.personagem_id=?"
            params.append(await self.character(user))
        if actor is not None:
            query += " AND l.administrador_id=?"
            params.append(actor)
        if field is not None:
            query += " AND l.campo=?"
            params.append(field)
        return await self.rows(
            query + " ORDER BY l.id DESC LIMIT 10 OFFSET ?", *params, self.offset(page)
        )
