"""Transições da missão. O chamador mantém o painel e os prêmios na mesma transação."""

import random
import time

import config
from game import GameError
from utils import role_ids

from .regras import (
    RACES,
    RANKS,
    RULES,
    add_completions,
    available,
    check_time,
    rank_stages,
    require_place,
    weekly_stages,
)


def check_route(key, roles, guild, channel, bindings, data, now):
    """Valida os mesmos requisitos na consulta do catálogo e ao aceitar."""
    test = config.in_test_mode(guild)
    if not test and not roles & RACES:
        raise GameError("É preciso ter um cargo de raça para iniciar missões.")
    oni = config.ONI in roles
    if key in ("semanal", "semanal-oni", "semanal-humano"):
        category = "semanal"
        if test and key != "semanal":
            oni = key == "semanal-oni"
        key = "semanal"
        if not test and data["nivel"] < 15:
            raise GameError(
                "A semanal exige nível 15. A equipe pode registrar seu nível com `!nivelmissao`."
            )
    elif key == "diaria":
        category = key
    else:
        category = "rank"
        if key not in RANKS:
            raise GameError("Missão desconhecida. Consulte `!missoes`.")
        if key not in available(roles, test):
            raise GameError("Seu cargo atual não permite essa missão de rank.")
        oni = RANKS[key]["oni"]
    if not test and category != "diaria":
        require_place(key, channel, bindings, guild)
    check_time(data, category + "_ate", now, test)
    return category, key, oni


async def begin(db, member, channel, key, now=None):
    # O módulo de batalhas registra o painel que também chama este fluxo.
    from cogs.batalhas.combat import FIGHT, start_fight

    now = int(time.time()) if now is None else now
    uid = member.id
    roles = role_ids(member)
    test = config.in_test_mode(db.id)
    data = await db.progress(uid)
    bindings = await db.mission_channels()
    if await db.panel_message("luta", uid):
        raise GameError("Você já tem uma batalha. Use `!missao retomar` ou `!missao abandonar`.")
    if await db.hunting(uid):
        raise GameError("Conclua a caça ao boss antes de iniciar uma missão.")
    if await db.training(uid):
        raise GameError("Conclua ou cancele o treino antes de começar uma missão.")
    category, key, oni = check_route(key, roles, db.id, channel, bindings, data, now)
    if category == "semanal":
        await db.sync_skill_group(uid, roles)
        stages = weekly_stages(oni, roles, len(await db.skills(uid)))
        name = "Semanal • " + ("Oni" if oni else "Caçador")
    elif category == "diaria":
        name = "Desafio diário • prática"
        pool = ["oni1", "oni2"] if oni else ["mizunoto", "mizunoe", "kanoto", "kanoe"]
        stages = rank_stages(random.choice(pool), FIGHT["enemies"] | RULES["npcs"])
    else:
        name = RANKS[key]["name"]
        stages = rank_stages(key, FIGHT["enemies"] | RULES["npcs"])
    quest = {
        "category": category,
        "key": key,
        "name": name,
        "channel": channel.id,
        "oni": oni,
        "stage": 0,
        "school": "",
        "stages": stages,
    }
    if test:
        roles = (roles - {config.ONI, config.MUZAN}) | ({config.ONI} if oni else {config.HUMAN})
    return start_fight(await db.player(uid), roles, stages[0]["enemy"], guild_id=db.id, quest=quest)


def verify_active(db, quest, member, channel_id):
    if config.in_test_mode(db.id):
        return
    if channel_id != quest["channel"]:
        raise GameError(f"Retome no canal original <#{quest['channel']}>.")
    roles = role_ids(member)
    if (
        not roles & RACES
        or (config.ONI in roles) != bool(quest["oni"])
        or (quest["category"] == "rank" and quest["key"] not in available(roles))
    ):
        raise GameError("Seu cargo mudou. Use `!missao abandonar` para encerrar.")


async def finish(db, uid, state, *, abandon=False, now=None):
    """O painel ainda existe. Só o último NPC paga. Reset equivale a fuga."""
    now = int(time.time()) if now is None else now
    q = state["quest"]
    category = q["category"]
    chat_test = config.has_test_channel(db.id)
    data = await db.progress(uid)
    victory = not abandon and state["enemy_hp"] == 0 and state["end"] == "🏆 Missão cumprida"
    if victory and q["stage"] + 1 < len(q["stages"]):
        q["stage"] += 1
        nxt = q["stages"][q["stage"]]
        state.update(
            enemy=nxt["enemy"],
            enemy_hp=nxt["hp"],
            end="",
            turn=1,
            used={},
            ready={},
            log=f"Primeiro adversário derrotado! Agora enfrente **{nxt['name']}**.",
        )
        return
    if not victory:
        escaped = abandon or state["end"] == "🏃 Fuga"
        result = "Fuga" if escaped else "Derrota"
        detail = "Sem recompensas."
        if category == "semanal" and escaped:
            data["semanal_ate"] = now + 3 * 86400
            if not chat_test:
                detail += " Nova tentativa em três dias."
    else:
        result = "Vitória"
        if category == "semanal":
            tokens = 2 + sum(s["tokens"] for s in q["stages"])
            data["tokens"] += tokens
            data["semanal_ate"] = now + 7 * 86400
            detail = f"+{tokens} tokens, incluindo 2 pela conclusão."
            if not chat_test:
                detail += f" Próxima semanal <t:{data['semanal_ate']}:R>."
        elif category == "diaria":
            data["diaria_ate"] = now + 86400
            detail = "Desafio diário concluído. Prática sem prêmio de rank."
        else:
            data["rank_ate"] = now + (40 if q["oni"] else 20) * 60
            player = await db.player(uid)
            milestone = add_completions(player, data, q["oni"])
            roll = random.randint(1, 100)
            scroll = roll >= 96
            data["pergaminhos"] += int(scroll)
            detail = (
                f"Missões **{data['concluidas']}** • 🎲 {roll}/100"
                + (" • +1 Pergaminho Místico!" if scroll else " • Pergaminho em 96+.")
                + milestone
            )
            if not chat_test:
                detail += f"\nPróxima missão <t:{data['rank_ate']}:R>."
            if milestone:
                await db.save(uid, player)
    await db.save_progress(uid, data)
    await db.record_activity(uid, now, category, q["name"], result, detail)
    if result == "Derrota" and chat_test:
        state["log"] += "\n" + detail
    else:
        state["log"] = detail
    if config.in_test_mode(db.id):
        state["log"] += "\n🧪 No teste você pode repetir imediatamente."


async def buy_scroll(db, uid):
    data = await db.progress(uid)
    note = "Simulação sem custo • +1 pergaminho"
    if not config.has_test_channel(db.id):
        if data["tokens"] < 5:
            raise GameError("Você precisa de 5 tokens para comprar um pergaminho.")
        data["tokens"] -= 5
        note = "−5 tokens • +1 pergaminho"
    data["pergaminhos"] += 1
    await db.save_progress(uid, data)
    await db.record_activity(uid, int(time.time()), "loja", "Pergaminho Místico", "Compra", note)
    return data
