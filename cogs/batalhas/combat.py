"""Regras de combate sem chamadas à API do Discord."""

import random
import re

from cogs.batalhas import tatica
from cogs.missoes.regras import SCHOOLS
from cogs.tecnicas.catalog import TECHNIQUES, check_access, technique_key
from config import MUZAN, ONI, in_test_mode
from game import STATUS_ROLES, GameError, character_class, load_data, normalize

FIGHT = load_data("luta")
MOVES = load_data("golpes_luta")
TEST_STATS = {"Vida": 1000, "Velocidade": 30, "Fôlego": 1000, "Energia": 1000}


def battle_stats(player, guild_id):
    """Completa apenas os atributos zerados na cópia usada pela batalha de teste."""
    if not in_test_mode(guild_id):
        return player
    return player | {k: value for k, value in TEST_STATS.items() if not player.get(k)}


def level(roles, key):
    return max((i for i, role in enumerate(STATUS_ROLES[key], 1) if int(role) in roles), default=0)


def opponent(state):
    quest = state.get("quest")
    if quest:
        return quest["stages"][quest["stage"]]
    return FIGHT["enemies"][state["enemy"]]


def finisher(state):
    return "Devorar" if state.get("quest", {}).get("oni") else "Decapitar"


def start_fight(player, roles, enemy, *, guild_id=None, quest=None):
    player = battle_stats(player, guild_id)
    if not quest and enemy not in FIGHT["enemies"]:
        raise GameError("Escolha oni1, oni2, oni3, oni4, oni5, oni6 ou oni8.")
    if min(player["Vida"], player["Velocidade"]) <= 0:
        raise GameError("Peça a um registrador para preencher Vida e Velocidade antes de lutar.")
    if character_class(roles) in (ONI, MUZAN):
        resource = "Energia"
        recovery = max((FIGHT["recovery"].get(str(r), 70) for r in roles), default=70)
    else:
        resource = "Fôlego"
        control = level(roles, "controle")
        recovery = (80 + 20 * min(control, 3)) * (2 if control >= 4 else 1)
    return {
        "enemy": enemy,
        "hp": player["Vida"],
        "maximum": player["Vida"],
        "enemy_hp": quest["stages"][0]["hp"] if quest else FIGHT["enemies"][enemy]["hp"],
        **({"quest": quest} if quest else {}),
        "turn": 1,
        "attack": player["Velocidade"],
        "resource": resource,
        "pool": player[resource],
        "capacity": player[resource],
        "recovery": recovery,
        "strength": max(0, level(roles, "forca") - 1) * 10,
        "used": {},
        "ready": {},
        "log": "Escolha sua ação." if quest else "Um oni apareceu. Escolha sua ação.",
        "end": "",
    }


def known_abilities(roles, skills, *, guild_id=None):
    if in_test_mode(guild_id):
        return list(FIGHT["abilities"] | FIGHT["roles"])
    names = [k for k, i in FIGHT["abilities"].items() if i in skills]
    for key, role in FIGHT["roles"].items():
        if int(role) in roles and (not key.startswith("marca-") or 20 in skills):
            names.append(key)
    return names


def stunned(state):
    return state["resource"] == "Energia" and state["pool"] == 0 and state["capacity"] > 0


def verify_move(state, name, uid, roles, moves=MOVES, *, guild_id=None):
    if stunned(state):
        raise GameError("Sem energia. Use Descansar para passar o turno de atordoamento.")
    if name not in moves or name not in TECHNIQUES:
        raise GameError("Golpe indisponível no modo automático. Consulte o botão Habilidades.")
    quest = state.get("quest", {})
    if (
        quest.get("category") == "semanal"
        and quest["school"]
        and name in SCHOOLS
        and SCHOOLS[name] != quest["school"]
    ):
        raise GameError(f"Na semanal você já escolheu a escola {quest['school']}.")
    move = moves[name]
    check_access(TECHNIQUES[name], uid, roles, guild_id=guild_id)
    if not in_test_mode(guild_id) and move["resource"] not in ("ambos", state["resource"]):
        raise GameError("Esse golpe usa outro recurso.")
    if state["pool"] < move["cost"]:
        raise GameError(f"Você precisa de {move['cost']}K de {state['resource']}.")
    if "uses" in move and state["used"].get(name, 0) >= move["uses"]:
        raise GameError("O limite de usos desse golpe foi atingido.")
    if state["ready"].get(name, 0) > state["turn"]:
        raise GameError(f"Esse golpe volta na rodada {state['ready'][name]}.")
    return move


def _roll_exchange(state, action, power, move, attack, dodged, dice):
    """Regras da luta livre, semanal e servidores sem o teste tático."""
    enemy = state["enemy"]
    choice, defense, reaction = dice or (random.randint(1, 10) for _ in range(3))
    enemy_action = "atacar" if choice <= 6 else "defender" if choice <= 8 else "desviar"
    damage = attack if choice <= 6 else 0
    hit = 0
    if action in ("atacar", "tecnica"):
        hit = power
        if enemy_action == "defender" and not move.get("unblockable"):
            hit = (
                (power * move.get("blocked_percent", 0) + 99) // 100
                if defense >= 6
                else (power + 1) // 2
            )
        if enemy_action == "desviar" and defense >= 7 and not move.get("unavoidable"):
            hit = (power * dodged + 99) // 100
    elif action == "defender":
        damage = 0 if reaction >= 6 else (damage + 1) // 2
    elif action == "desviar" and damage and reaction >= 7:
        damage = 0
        hit = (power + 1) // 2
    if enemy == "slayer5" and state["turn"] <= 2:
        hit = 0
    if "quest" in state and enemy == "oni5" and damage:
        damage += 10
    if "quest" in state and enemy == "oni6" and damage and hit < state["enemy_hp"]:
        # A presa perde a próxima ação, o NPC age sozinho nessa rodada.
        state["turn"] += 1
        if random.randint(1, 10) <= 6:
            damage += opponent(state)["attack"]
        enemy_action += " e prendeu você por uma rodada"
    return hit, damage, enemy_action


def take_turn(state, action, uid, roles, technique=None, *, dice=None, moves=MOVES, guild_id=None):
    if state["end"]:
        raise GameError("A luta já terminou.")
    if state["enemy_hp"] == 0:
        if action != "finalizar":
            raise GameError("O adversário caiu. Finalize a luta.")
        state.update(end="🏆 Missão cumprida", log="Você venceu a batalha!")
        return
    if action == "fugir":
        state.update(end="🏃 Fuga", log="Você escapou da batalha.")
        return
    if "quest" in state and state["enemy"] in ("oni5", "oni6") and action == "defender":
        raise GameError("Defesa comum ineficaz neste encontro. Use Desviar.")
    if action not in ("atacar", "defender", "desviar", "recuperar", "tecnica"):
        raise GameError("Ação inválida para esta rodada.")
    if stunned(state) and action != "recuperar":
        raise GameError("Sem energia. Use Descansar para passar o turno de atordoamento.")
    # Decida com o estado mostrado na embed, antes de gastar o recurso do jogador.
    stance = tatica.plan(state, guild_id)
    move = {}
    power = state["attack"] + state["strength"]
    if action == "tecnica":
        technique = technique_key(technique or "")
        move = verify_move(state, technique, uid, roles, moves, guild_id=guild_id)
        if state.get("quest", {}).get("category") == "semanal" and technique in SCHOOLS:
            state["quest"]["school"] = SCHOOLS[technique]
        power = move["damage"] + state["strength"]
        if move.get("double_at_40") and state["hp"] * 100 <= state["maximum"] * 40:
            power *= 2
        state["used"][technique] = state["used"].get(technique, 0) + 1
        state["ready"][technique] = state["turn"] + move.get("cooldown", 0) + 1
        state["pool"] -= move["cost"]
    if action == "recuperar":
        if state["pool"] == state["capacity"]:
            raise GameError("Seu recurso já está no máximo.")
        state["pool"] = min(state["capacity"], state["pool"] + state["recovery"])

    enemy = state["enemy"]
    attack = opponent(state)["attack"]
    dodged = move.get("dodged_percent", 0)
    if move.get("first_dodge_percent") and state["used"][technique] == 1:
        dodged = move["first_dodge_percent"]
    if stance:
        kind = tatica.action_type(action, move)
        hit, damage = tatica.exchange(
            stance, kind, power, attack, blocked=move.get("blocked_percent", 0), dodged=dodged
        )
        tatica.remember(state, kind, stance)
        enemy_action = stance.name
        hit, damage, pinned = tatica.effects(
            enemy, state["turn"], hit, damage, attack, state["enemy_hp"]
        )
        if pinned:
            state["turn"] += 1
        log = f"Você usou **{technique or action}** contra **{enemy_action}**."
        if detail := tatica.describe(stance, action, hit, damage):
            log += " " + detail
        if pinned:
            log += " As teias prenderam você por um turno e o oni atacou de novo."
    else:
        hit, damage, enemy_action = _roll_exchange(state, action, power, move, attack, dodged, dice)
        log = f"Você escolheu **{technique or action}** e o adversário escolheu **{enemy_action}**."
    state["enemy_hp"] = max(0, state["enemy_hp"] - hit)
    state["hp"] = max(0, state["hp"] - damage)
    state["log"] = f"{log} Dano causado **{hit}K** • recebido **{damage}K**."
    if state["enemy_hp"] == 0:
        state["hp"] = max(1, state["hp"])
        state["log"] += f" Use **{finisher(state)}** para finalizar."
    elif enemy == "oni7" and state["turn"] >= 3:
        state["end"] = "⏳ O inocente foi atingido"
    elif state["hp"] == 0:
        state["end"] = "☠️ Derrota"
    elif move.get("cost") and state["pool"] == 0 and state["resource"] == "Fôlego":
        state["end"] = "💨 Desmaio por falta de fôlego"
    else:
        if stunned(state):
            state["log"] += " Sem energia. Use Descansar para passar um turno atordoado."
        state["turn"] += 1


def number(value, minimum=0, maximum=9999999):
    if not re.fullmatch(r"[0-9]{1,7}", value) or not minimum <= int(value) <= maximum:
        raise GameError(f"Use um inteiro entre {minimum} e {maximum}.")
    return int(value)


def add_fighter(state, name, maximum, hp):
    fighters = state["fighters"]
    if len(fighters) >= 6:
        raise GameError("O painel já tem seis combatentes.")
    if not name or len(name) > 60:
        raise GameError("Informe o nome de um NPC ou uma menção.")
    if any(f["name"] == name for f in fighters.values()):
        raise GameError("Esse combatente já está no painel.")
    slot = next(str(i) for i in range(1, 7) if str(i) not in fighters)
    maximum = number(maximum, 1)
    current = number(hp, 0, maximum) if hp else maximum
    fighters[slot] = {"name": name, "hp": current, "maximum": maximum, "skills": {}}


def update_pvp(state, action, values):
    fighters = state["fighters"]
    if action == "proximo":
        state["turn"] += 1
        for fighter in fighters.values():
            for skill in fighter["skills"].values():
                for field in ("cooldown", "active"):
                    skill[field] = max(0, skill[field] - 1)
        return
    if action == "fim":
        state["end"] = True
        return
    slot = values["slot"]
    if slot not in fighters:
        raise GameError("Escolha o número de um combatente da lista.")
    fighter = fighters[slot]
    if action == "remover":
        del fighters[slot]
    elif action == "vida":
        change = values["change"]
        if not re.fullmatch(r"[+-]?[0-9]{1,7}", change):
            raise GameError("Use -30 para dano ou +30 para cura.")
        delta = int(change) if change.startswith("+") else -abs(int(change))
        fighter["hp"] = min(fighter["maximum"], max(0, fighter["hp"] + delta))
    elif action == "habilidade":
        name = normalize(values["name"])
        if not re.fullmatch(r"[\w -]{1,24}", name):
            raise GameError("Use até 24 letras, números, espaços ou traços no nome.")
        skills = fighter["skills"]
        current = skills.get(name, {})
        if current.get("cooldown"):
            raise GameError("A habilidade está em recarga.")
        if name not in skills and len(skills) >= 10:
            raise GameError("O painel comporta dez habilidades por combatente.")
        limit = current.get("limit", number(values["uses"] or "0", maximum=999))
        used = current.get("used", 0)
        if limit and used >= limit:
            raise GameError("Sem usos restantes.")
        skills[name] = {
            "limit": limit,
            "used": used + 1,
            "cooldown": number(values["cooldown"] or "0", maximum=9),
            "active": number(values["active"] or "0", maximum=9),
        }
