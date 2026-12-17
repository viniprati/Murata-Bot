"""Importa uma cópia JSON das variáveis de membros. Veja docs/migracao.md."""

import argparse
import asyncio
import json
import re
from pathlib import Path

import config
from database import Database
from game import DEFAULTS, SKILLS, GameError, image_url

IMAGES = {"Apa", "ApaHib", "ApaOni", "ApaMu"}
LISTS = {"habslimite", "habsextra"}


def snowflake(value):
    if not re.fullmatch(r"[1-9][0-9]{14,18}", str(value)) or int(value) >= 2**63:
        raise GameError("ID inválido. Use o ID numérico do Discord.")
    return int(value)


def parse_member(row):
    if not isinstance(row, dict):
        raise GameError("Cada membro deve ser um objeto JSON.")
    uid = snowflake(row.get("user_id"))
    player = DEFAULTS.copy()
    skills = set()
    for field, value in row.items():
        if field == "user_id":
            continue
        if field in DEFAULTS:
            if not re.fullmatch(r"[0-9]{1,12}", str(value)):
                raise GameError(f"{field} precisa ser um inteiro não negativo.")
            player[field] = int(value)
        elif field in IMAGES:
            if value not in (None, 0, "0", "nil", ""):
                player[field] = image_url(str(value))
        elif field == "Cor":
            if not re.fullmatch(r"#?[a-fA-F0-9]{6}", str(value)):
                raise GameError("Use uma cor hexadecimal de seis dígitos.")
            player["Cor"] = str(value)
        elif field in LISTS:
            if value in (None, 0, "0", "nil", ""):
                continue
            for entry in str(value).split("|"):
                if not entry:
                    continue
                if not entry.isdecimal() or len(entry) > 2 or int(entry) not in SKILLS:
                    raise GameError(f"ID de habilidade inválido em {field}.")
                skill = int(entry)
                if SKILLS[skill]["extra"] != (field == "habsextra"):
                    raise GameError(f"Habilidade #{skill} na lista errada.")
                skills.add(skill)
        else:
            raise GameError(f"Campo desconhecido em {uid} — {field}.")
    return uid, player, sorted(skills)


class PreviewComplete(Exception):
    """Encerra a simulação com rollback da transação."""


async def import_members(database, document, *, apply=False):
    if not isinstance(document, dict) or not isinstance(document.get("members"), list):
        raise GameError("O arquivo deve conter guild_id e a lista members.")
    guild = snowflake(document.get("guild_id"))
    if config.ALLOWED_GUILD_IDS and guild not in config.ALLOWED_GUILD_IDS:
        raise GameError("Servidor fora de ALLOWED_GUILD_IDS.")
    try:
        async with database.session(guild, command="importacao") as db:
            for index, row in enumerate(document["members"], 1):
                try:
                    uid, player, skills = parse_member(row)
                    if await db.character(uid) is not None:
                        raise GameError(f"Já existe uma ficha ou habilidade para {uid}.")
                    await db.save(uid, player)
                    for skill in skills:
                        await db.change_skill(uid, skill)
                except GameError as error:
                    raise GameError(f"Membro {index} — {error}") from error
            if not apply:
                raise PreviewComplete
    except PreviewComplete:
        pass
    return len(document["members"])


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arquivo", type=Path)
    parser.add_argument(
        "--aplicar", action="store_true", help="Grava fichas novas sem substituir as existentes."
    )
    args = parser.parse_args()
    db = Database(config.DATABASE_PATH)
    try:
        document = json.loads(args.arquivo.read_text(encoding="utf-8"))
        await db.open(preview=not args.aplicar)
        count = await import_members(db, document, apply=args.aplicar)
    except (OSError, ValueError, GameError) as error:
        parser.error(str(error))
    finally:
        await db.close()
    if args.aplicar:
        print("1 ficha importada." if count == 1 else f"{count} fichas importadas.")
    else:
        result = "1 ficha válida" if count == 1 else f"{count} fichas válidas"
        print(f"Simulação concluída com {result}. Nenhuma ficha foi gravada.")


if __name__ == "__main__":
    asyncio.run(main())
