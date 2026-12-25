"""Caças narradas. O sorteio, os custos e a entrega ficam no banco do bot."""

import random
import re
import time

import config
from cogs.tecnicas.catalog import TECHNIQUES
from game import RANKS, GameError, weighted_choice
from utils import embed, role_ids

from .regras import (
    HASHIRA,
    LOWER,
    NARRATOR,
    RACES,
    UPPER,
    add_completions,
    add_rolls,
    require_place,
)

TIERS = ("Comum", "Incomum", "Raro", "Épico", "Lendário", "Mítico")
# Créditos de missão ou corpos, rolls, status extra, dinheiro, níveis, kills, garantidos e choose.
REWARDS = (
    (2, 3, 50, 5000, 0, 0, ["Controle +1"], ["HalfSkip", "3 rolls", "Força +1"]),
    (
        4,
        5,
        0,
        7500,
        3,
        0,
        ["Força ou Reflexo +1"],
        ["HalfSkip", "5 rolls", "Reflexos e Controle +1", "HalfSkip"],
    ),
    (6, 8, 75, 12500, 5, 1, ["1 up à escolha"], ["Rank +1", "HalfSkip", "1 up all"]),
    (
        10,
        10,
        150,
        20000,
        7,
        1,
        ["1 up à escolha"],
        ["Timeskip", "200K extra", "1 up all", "Estilo à escolha", "SlotRK", "SlotFam", "Rank +1"],
    ),
    (
        15,
        15,
        250,
        45000,
        10,
        2,
        ["HalfSkip", "Rank +1"],
        [
            "Timeskip",
            "350K extra",
            "Força Desumana ou Reflexo 3",
            "250K de status",
            "Estilo à escolha",
            "Slots Resp/Kekki e Família",
        ],
    ),
    (
        25,
        20,
        300,
        50000,
        10,
        2,
        ["Rank +1", "Timeskip"],
        [
            "Timeskip",
            "400K extra",
            "Slot Resp/Kekki ou Família na próxima vida",
            "Força Desumana ou Reflexo 3",
            "Estilo à escolha",
        ],
    ),
)
# Os cargos especiais de Hashira e Lua também podem chegar pelo cargo de grupo.
HUNTERS = {int(r["roles"][-1]) for r in RANKS if r["kind"] == "Humano" and r["limit"] >= 325} | {
    HASHIRA
}
DEMONS = {int(r["roles"][-1]) for r in RANKS if r["kind"] == "Oni" and r["limit"] >= 400} | {
    UPPER,
    LOWER,
}


def catalog(table):
    bosses = []
    for entry in TECHNIQUES[table]["responses"]:
        text = entry["text"]
        name = re.search(r"\[([^\]]+)\]\(", text)[1].strip()
        tier = next(i for i, c in enumerate("⚪🟢🔵🟣🟡🔴") if c in text.split("Drops")[-1])
        drops = re.findall(r"〙•\s*(.+?)\s*\(\+roll 10, \+(\d+)", text.split("Drops")[-1])
        bosses.append(
            {"name": name, "tier": tier, "weight": entry["weight"], "text": text, "drops": drops}
        )
    return bosses


TABLES = {name: catalog(name) for name in ("cacar-boss-oni", "cacar-boss-humano")}


def narrates(member):
    return member.guild.id == config.TEST_GUILD_ID or NARRATOR in role_ids(member)


def draw(table, tier=None):
    choices = TABLES[table]
    return choices.index(weighted_choice([x for x in choices if tier is None or x["tier"] == tier]))


async def spend(db, user, now, reason):
    data = await db.progress(user)
    if data["pergaminhos"]:
        data["pergaminhos"] -= 1
        await db.save_progress(user, data)
        note = "−1 Pergaminho Místico"
    elif db.id == config.TEST_GUILD_ID:
        note = "Simulação sem custo"
    else:
        raise GameError("O líder precisa de um Pergaminho Místico. Use `!pergaminho`.")
    await db.record_activity(user, now, "boss", reason, "Sorteio", note)


async def summon(db, channel, members, now):
    test = db.id == config.TEST_GUILD_ID
    if (
        not members
        or len({m.id for m in members}) != len(members)
        or any(m.bot or m.guild.id != db.id for m in members)
    ):
        raise GameError("Mencione cada participante uma vez. O primeiro paga o pergaminho.")
    oni = config.ONI in role_ids(members[0])
    upper = sum(UPPER in role_ids(m) for m in members)
    if not test:
        require_place("boss", channel, await db.mission_channels(), db.id)
        if upper and (upper > 1 or len(members) > 2):
            raise GameError(
                "Uma Lua Superior só pode levar um outro oni que não seja Lua Superior."
            )
    for m in members:
        if (
            await db.hunting(m.id)
            or await db.training(m.id)
            or await db.panel_message("luta", m.id)
        ):
            raise GameError("Participante já está em atividade.")
        if not test:
            roles = role_ids(m)
            if (
                (config.ONI in roles) != oni
                or not roles & RACES
                or not roles & (DEMONS if oni else HUNTERS)
            ):
                raise GameError("Equipe da mesma raça, a partir de Mizunoe ou Oni Especial.")
            if (await db.progress(m.id))["nivel"] < 20:
                raise GameError("Todos precisam de nível 20. Confira `!nivelmissao`.")
    table = "cacar-boss-humano" if oni else "cacar-boss-oni"
    await spend(db, members[0].id, now, "Invocação")
    cur = await db.conn.execute(
        "INSERT INTO cacas(servidor_id,canal,tabela,primeiro,segundo) VALUES (?,?,?,?,?)",
        (db.id, channel.id, table, draw(table), draw(table)),
    )
    for i, m in enumerate(members):
        await db.conn.execute(
            "INSERT INTO equipe_caca VALUES (?,?,?,?)",
            (cur.lastrowid, await db.character(m.id, create=True), i, oni),
        )


async def reward(db, uid, oni, boss, count, now):
    data = await db.progress(uid)
    player = await db.player(uid)
    tier = boss["tier"]
    credit, rolls, extra, cash, levels, kills, guaranteed, choices = REWARDS[tier]
    if tier == 4 and count == 2:
        kills = 1
    if oni:
        data["corpos"] += credit
        text = f"+{credit} corpos"
    else:
        text = f"+{credit} missões" + add_completions(player, data, False, credit)
    data["dinheiro"] += cash
    data["nivel"] += levels
    player["Kills"] += kills
    player["StatusExtra"] += extra
    add_rolls(player, rolls)
    text += (
        f" • {rolls} rolls all • {cash} money • {levels} níveis • {kills} kills • {extra}K extra"
    )
    pending = []
    for item in [*guaranteed, random.choice(choices)]:
        if item in ("HalfSkip", "Timeskip", "SlotFam", "SlotRK"):
            player[item] += 1
        elif item.endswith(" rolls"):
            add_rolls(player, int(item.split()[0]))
        elif item.endswith("K extra"):
            player["StatusExtra"] += int(item.split("K")[0])
        elif item == "Slots Resp/Kekki e Família":
            player["SlotRK"] += 1
            player["SlotFam"] += 1
        else:
            pending.append(item)
            continue
        text += " • " + item
    for name, minimum in boss["drops"]:
        if random.randint(1, 10) >= int(minimum):
            await db.give_loot(uid, name)
            text += " • " + name
    if not boss["drops"] and "Item a Escolha" in boss["text"]:
        pending.append("Item à escolha")
    if pending:
        text += "\nEquipe precisa validar • " + ", ".join(pending)
    await db.save(uid, player)
    await db.save_progress(uid, data)
    await db.record_activity(uid, now, "boss", boss["name"], "Vitória", text)
    return text


def hunt_card(hunt):
    options = [TABLES[hunt["table"]][i] for i in hunt["options"]]
    team = " · ".join(f"<@{u}>" for u, _ in hunt["team"])
    if hunt["choice"]:
        current = options[hunt["choice"] - 1]
        result = embed("👹 " + current["name"], current["text"])
        result.add_field(name="Equipe", value=team)
        result.add_field(
            name="Narração",
            value="Mais de uma escola dobra os usos do boss, exceto formas de família e habilidades. Ao fim, use `!boss vencer` ou `!boss derrota`.",
            inline=False,
        )
    else:
        result = embed("📜 Escolha do boss", team + "\nO primeiro participante é o líder.")
        for i, b in enumerate(options, 1):
            result.add_field(name=f"{i} • {b['name']}", value=TIERS[b["tier"]], inline=False)
        result.add_field(
            name="Narrador",
            value="`!boss escolher 1` ou `!boss escolher 2`"
            + (
                ""
                if hunt["raised"]
                else "\n`!boss elevar 1` ou `!boss elevar 2` custa mais um pergaminho."
            ),
            inline=False,
        )
    return result


async def hunt_action(db, member, channel, action, option=0, members=()):
    hunt = await db.hunt(channel.id)
    if action == "ver" and hunt:
        return hunt_card(hunt)
    if not narrates(member):
        raise GameError(f"Peça ao narrador <@&{NARRATOR}> para conduzir a caça.")
    now = int(time.time())
    if action == "invocar":
        if hunt:
            raise GameError("Já existe uma caça neste canal. Consulte `!boss`.")
        await summon(db, channel, members, now)
        return hunt_card(await db.hunt(channel.id))
    if not hunt:
        raise GameError("Use `!boss invocar @líder [@aliados]` para iniciar uma caça.")
    table = hunt["table"]
    if action in ("elevar", "escolher"):
        if option not in (1, 2) or hunt["choice"]:
            raise GameError("Escolha 1 ou 2 antes de iniciar o combate.")
        if action == "elevar":
            tier = TABLES[table][hunt["options"][option - 1]]["tier"]
            if tier >= 5 or hunt["raised"]:
                raise GameError("Essa caça não permite outra elevação.")
            await spend(db, hunt["team"][0][0], now, "Elevação")
            col = "primeiro" if option == 1 else "segundo"
            await db.conn.execute(
                f"UPDATE cacas SET {col}=?,elevado=1 WHERE id=?",
                (draw(table, tier + 1), hunt["id"]),
            )
        else:
            await db.conn.execute("UPDATE cacas SET escolha=? WHERE id=?", (option, hunt["id"]))
        return hunt_card(await db.hunt(channel.id))
    if action not in ("vencer", "derrota", "cancelar") or (
        not hunt["choice"] and action != "cancelar"
    ):
        raise GameError(
            "Escolha um boss e use `!boss vencer`, `!boss derrota` ou `!boss cancelar`."
        )
    result = embed("🏆 Caça concluída" if action == "vencer" else "Caça encerrada")
    for uid, oni in hunt["team"]:
        if action == "vencer":
            boss = TABLES[table][hunt["options"][hunt["choice"] - 1]]
            detail = await reward(db, uid, oni, boss, len(hunt["team"]), now)
        else:
            detail = "Sem prêmios. Pergaminhos usados não são devolvidos."
            await db.record_activity(uid, now, "boss", "Caça", action, detail)
        if len(result.fields) < 10 and len(result) + len(detail) < 5400:
            result.add_field(name=f"Participante {uid}", value=detail, inline=False)
    result.set_footer(
        text="Recibos individuais em !missoes historico • Níveis e dinheiro são locais."
    )
    await db.conn.execute("DELETE FROM cacas WHERE id=?", (hunt["id"],))
    return result
