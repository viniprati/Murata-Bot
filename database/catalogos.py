"""Carga inicial dos catálogos. Não substitui os valores ajustados em produção."""

import json

import config
from game import DEFAULTS, DONATABLE, INITIAL, ITEMS, SKILLS, load_data, normalize

FAMILIES = (
    "Agatsuma",
    "Ayaki",
    "Douma",
    "Haganezuka",
    "Hairo",
    "Hashibira",
    "Himejima",
    "Iguro",
    "Inadama",
    "Kamado",
    "Kanji",
    "Kanroji",
    "Kocho",
    "Kuwajima",
    "Managi",
    "Maru",
    "Mukago",
    "Numa",
    "Otakawa",
    "Rengoku",
    "Shabana",
    "Shinazugawa",
    "Soyama",
    "Tamio",
    "Tokito",
    "Tomioka",
    "Tsugikuni",
    "Tsuyuri",
    "Ubuyashiki",
    "Urokodaki",
    "Uzui",
    "Wakuraba",
    "Yahaba",
)


async def populate(conn):
    await conn.executemany(
        """INSERT OR IGNORE INTO habilidades(id,nome,categoria,extra,limite_padrao,sem_limite)
           VALUES (?,?,?,?,?,?)""",
        [
            (i, s["name"], s["group"], s["extra"], s["limit"] or 0, s["limit"] is None)
            for i, s in SKILLS.items()
        ],
    )
    await conn.executemany(
        "INSERT OR IGNORE INTO itens(codigo,nome,categoria,doavel,inicial) VALUES (?,?,?,?,?)",
        [
            (k, k, "roll" if k in INITIAL else "consumivel", k in DONATABLE, DEFAULTS[k])
            for k in (*INITIAL, *ITEMS)
        ],
    )
    await conn.executemany(
        "INSERT OR IGNORE INTO familias VALUES (?,?)",
        [(normalize(name), name) for name in FAMILIES],
    )
    await conn.executemany(
        """INSERT INTO vips(id,cargo_id) VALUES (?,?) ON CONFLICT(id)
           DO UPDATE SET cargo_id=excluded.cargo_id WHERE cargo_id!=excluded.cargo_id""",
        config.VIP_ROLES.items(),
    )
    for folder, table, child in (
        ("respiracoes", "respiracoes", "formas"),
        ("demon_arts", "kekkijutsus", "tecnicas"),
    ):
        for path in sorted((config.ROOT / "data" / "tecnicas" / folder).glob("*.json")):
            group = json.loads(path.read_text(encoding="utf-8"))
            # O primeiro cargo é o da escola. Os demais dão acesso de equipe.
            role = int(group["requires"][0]["roles"][0])
            await conn.execute(
                f"""INSERT INTO {table}(id,cargo_id) VALUES (?,?) ON CONFLICT(id)
                    DO UPDATE SET cargo_id=excluded.cargo_id WHERE cargo_id!=excluded.cargo_id""",
                (path.stem, role),
            )
            await conn.executemany(
                f"INSERT INTO {child} VALUES (?,?,?) ON CONFLICT(comando) DO NOTHING",
                [
                    (name, path.stem, int(name.removeprefix(path.stem)))
                    for name in group["commands"]
                ],
            )
    await conn.executemany(
        "INSERT OR IGNORE INTO respiracoes(id,cargo_id) VALUES (?,?)",
        [(key, int(data["role"])) for key, data in load_data("respiracoes_parciais").items()],
    )
    moves = load_data("golpes_luta")
    await conn.executemany(
        """INSERT INTO golpes_luta(comando,dano,custo,recurso,usos,recarga,indefensavel,inevitavel)
           VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(comando) DO NOTHING""",
        [
            (
                name,
                m["damage"],
                m["cost"],
                m["resource"],
                m.get("uses"),
                m.get("cooldown"),
                m.get("unblockable", False),
                m.get("unavoidable", False),
            )
            for name, m in moves.items()
        ],
    )
