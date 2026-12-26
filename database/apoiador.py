"""Recibo da ficha atual, exclusivo do banco de testes da Night Vision."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Claim:
    interaction: int
    months: int
    roll: int
    cap: int
    prize: str | None = None


async def prepare_sandbox(db):
    # A conta de missões é apagada nos dois resets. A data do primeiro
    # apoio fica no histórico e sobrevive à troca de ficha.
    await db.conn.execute(
        """CREATE TABLE IF NOT EXISTS resgates_apoiador (
               personagem_id INTEGER PRIMARY KEY
                   REFERENCES progresso_missoes(personagem_id) ON DELETE CASCADE,
               interacao INTEGER NOT NULL UNIQUE,
               meses INTEGER NOT NULL CHECK (meses IN (0, 1, 3, 6)),
               dado INTEGER NOT NULL CHECK (dado BETWEEN 1 AND 1000),
               teto INTEGER NOT NULL CHECK (teto > 0),
               premio TEXT
           ) STRICT"""
    )


async def first_support(db, user):
    row = await db.one(
        """SELECT min(momento) FROM historico_missoes
           WHERE personagem_id=? AND categoria='apoiador'""",
        await db.character(user),
    )
    return row[0]


async def current_claim(db, user):
    row = await db.one(
        """SELECT interacao,meses,dado,teto,premio FROM resgates_apoiador
           WHERE personagem_id=?""",
        await db.character(user),
    )
    return Claim(*row) if row else None


async def save_claim(db, user, claim):
    pid = await db.character(user, create=True)
    await db.conn.execute(
        "INSERT OR IGNORE INTO progresso_missoes(personagem_id) VALUES (?)", (pid,)
    )
    await db.conn.execute(
        """INSERT INTO resgates_apoiador(personagem_id,interacao,meses,dado,teto)
           VALUES (?,?,?,?,?)""",
        (pid, claim.interaction, claim.months, claim.roll, claim.cap),
    )


async def select_prize(db, user, interaction, prize):
    result = await db.conn.execute(
        """UPDATE resgates_apoiador SET premio=?
           WHERE personagem_id=? AND interacao=? AND premio IS NULL""",
        (prize, await db.character(user), interaction),
    )
    return result.rowcount == 1
