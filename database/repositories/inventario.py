from game import GameError

from .base import Repository


class Inventario(Repository):
    async def movement(self, item, amount, *, source=None, target=None):
        await self.conn.execute(
            """INSERT INTO transacoes
            (servidor_id,origem_id,destino_id,item_id,quantidade,tipo,autor_id)
            VALUES (?,?,?,?,?,?,?)""",
            (self.id, source, target, item, amount, self.command or "ajuste", self.actor),
        )

    async def update_inventory(self, pid, before, after):
        changed = [(v, pid, k) for k, v in after.items() if before[k] != v]
        if not changed:
            return
        await self.conn.executemany(
            """INSERT INTO inventarios(quantidade,personagem_id,item_id) VALUES (?,?,?)
               ON CONFLICT(personagem_id,item_id) DO UPDATE SET quantidade=excluded.quantidade""",
            changed,
        )
        for amount, _, field in changed:
            delta = amount - before[field]
            if self.command not in ("migracao", "importacao"):
                await self.movement(
                    field,
                    abs(delta),
                    source=pid if delta < 0 else None,
                    target=pid if delta > 0 else None,
                )
            await self.audit(pid, field, before[field], amount)

    async def transfer(self, sender, target, field, quantity):
        if sender == target:
            raise GameError("Você não pode doar para si mesmo.")
        if not await self.one("SELECT 1 FROM itens WHERE codigo=? AND doavel=1", field):
            raise GameError("Este campo não pode ser doado.")
        origin = await self.character(sender, create=True)
        stock = await self.one(
            "SELECT quantidade FROM inventarios WHERE personagem_id=? AND item_id=?",
            origin,
            field,
        )
        balance = stock[0] if stock else 0
        if quantity.lower() == "all":
            amount = balance
        elif quantity.isdecimal():
            amount = int(quantity)
        else:
            raise GameError("Informe um inteiro positivo ou `all`.")
        if amount <= 0 or amount > balance:
            raise GameError(
                f"Quantidade inválida ou saldo insuficiente. Você tem {balance} de {field}."
            )
        dest = await self.character(target, create=True)
        updated = await self.conn.executemany(
            "UPDATE inventarios SET quantidade=quantidade+? WHERE personagem_id=? AND item_id=?",
            [(-amount, origin, field), (amount, dest, field)],
        )
        if updated.rowcount != 2:
            raise GameError("Inventário incompleto. A doação foi cancelada.")
        await self.movement(field, amount, source=origin, target=dest)
        return amount
