"""Duelo de treino da Night Vision. A intenção depende só do turno já publicado."""

from dataclasses import dataclass

import config
from cogs.missoes.regras import RANKS


@dataclass(frozen=True)
class Stance:
    name: str
    tell: str
    advice: str


STRIKE = Stance("ataque direto", "avança em linha reta", "Use `!desviar` para contra-atacar.")
SWEEP = Stance(
    "varredura", "gira o corpo para cobrir as laterais", "Use `!defender` para contra-atacar."
)
FEINT = Stance(
    "finta",
    "finge avançar e mira onde você vai cair depois do desvio",
    "Use `!atacar` antes que ele complete a finta.",
)
BREAK = Stance(
    "quebra de guarda",
    "ergue os braços para um golpe vertical",
    "Use `!desviar`. A guarda não segura esse golpe.",
)
BLOCK = Stance(
    "aparar",
    "fecha a guarda e espera seu golpe",
    "Use um golpe indefensável.",
)
EVADE = Stance(
    "esquiva",
    "se apoia na ponta dos pés e espera seu golpe",
    "Use um golpe inevitável.",
)
RESCUE = Stance(
    "avançar sobre o viajante",
    "ignora você e avança sobre o viajante",
    "Derrube-o até o terceiro turno. Veja as técnicas com `!golpes`.",
)
GUARDS = (BLOCK, EVADE)
ATTACKS = ("atacar", "perfurar", "rastrear", "certeiro")
ACTIONS = (*ATTACKS, "defender", "desviar", "recuperar")


def enabled(guild, quest):
    return config.has_test_channel(guild) and quest.get("category") in ("rank", "diaria")


def level(quest):
    return RANKS.get(quest["key"], {}).get("difficulty", 2)


def hint(state, stance, *, counter=None):
    if state["resource"] == "Energia" and state["pool"] == 0 and state["capacity"]:
        return "Sem energia. Use **Descansar** para voltar à luta."
    if state["enemy"] == "slayer5" and state["turn"] <= 2:
        return "Ele anula seu dano na abertura. Use `!defender` nos dois primeiros turnos."
    text = stance.tell.capitalize() + "."
    if level(state["quest"]) <= 2 or stance == RESCUE:
        text += "\n" + (counter or stance.advice)
    return text


def action_type(action, move):
    if action != "tecnica":
        return action
    if move.get("unblockable"):
        return "certeiro" if move.get("unavoidable") else "perfurar"
    return "rastrear" if move.get("unavoidable") else "atacar"


def describe(stance, action, hit, damage):
    if stance == FEINT:
        if damage:
            return "Ele antecipou seu desvio e acertou você na aterrissagem."
        return "Você leu a finta e encontrou uma abertura." if hit else "A isca falhou."
    if stance in GUARDS:
        if damage:
            return "Ele leu o golpe e contra-atacou."
        if hit:
            return "Sua técnica atravessou a reação dele."
        return "Você evitou dar a abertura que ele esperava."
    if stance == SWEEP and action == "desviar":
        return "O arco do golpe alcançou você durante o desvio."
    if stance == BREAK and action == "defender":
        return "O impacto rompeu sua guarda."
    if action in ("desviar", "defender") and hit:
        return "Você escapou do golpe e acertou no contra-ataque."
    return ""


def remember(state, action, stance):
    # Os mesmos contadores de uso e recarga das técnicas persistem com o painel.
    # Os prefixos separam esses contadores dos comandos que o jogador pode usar.
    for key, interval in (
        ("acao:" + action, 1),
        ("npc:" + stance.name, 3 if stance in GUARDS else 2),
    ):
        state["used"][key] = state["used"].get(key, 0) + 1
        state["ready"][key] = state["turn"] + interval


def exchange(stance, action, power, attack, *, blocked=0, dodged=0):
    """Calcula dano ao NPC e ao jogador, tanto na previsão quanto na jogada real."""
    hit = power if action in ATTACKS else 0
    if stance == RESCUE:
        return hit, 0
    if stance == FEINT:
        return hit, attack if action == "desviar" else 0
    if stance in GUARDS:
        if not hit:
            return 0, 0
        if stance == BLOCK and action in ("perfurar", "certeiro"):
            return hit, 0
        if stance == EVADE and action in ("rastrear", "certeiro"):
            return hit, 0
        percent = blocked if stance == BLOCK else dodged
        return (hit * percent + 99) // 100, (attack + 1) // 2
    if action == "desviar" and stance != SWEEP:
        return (power + 1) // 2, 0
    if action == "defender" and stance != BREAK:
        return ((power + 1) // 2 if stance == SWEEP else 0), 0
    return hit, attack


def forecast(state):
    # Sem energia o próximo turno é obrigatoriamente de descanso.
    if state["resource"] == "Energia" and not state["pool"] and state["capacity"]:
        return {"recuperar": 1}
    weights = {"atacar": 4, "desviar": 1}
    if state["enemy"] not in ("oni5", "oni6"):
        weights["defender"] = 1
    if state["pool"] < state["capacity"]:
        weights["recuperar"] = 5 if state["pool"] * 4 <= state["capacity"] else 1
    for action in ACTIONS:
        key = "acao:" + action
        if key not in state["ready"] or (action == "recuperar" and action not in weights):
            continue
        age = state["turn"] - state["ready"][key]
        if 0 <= age <= 2:
            weights[action] = weights.get(action, 0) + (3 - age) * min(3, state["used"][key])
    return weights


def options(state, difficulty, turn, previous=None):
    yield STRIKE
    if turn <= 1 or (state["enemy"] == "slayer5" and turn <= 2):
        return

    def ready(stance):
        return stance != previous and state["ready"].get("npc:" + stance.name, 0) <= turn

    counter = FEINT if state["enemy"] in ("oni5", "oni6") else SWEEP
    if "acao:desviar" in state["used"] and ready(counter):
        yield counter
    if difficulty >= 2 and "acao:defender" in state["used"] and ready(BREAK):
        yield BREAK
    # Uma reação defensiva deixa uma janela de dois turnos para o jogador agir.
    if turn >= (3 if difficulty <= 2 else 2) and all(ready(s) for s in GUARDS):
        yield BLOCK
        if difficulty >= 3:
            yield EVADE


def plan(state, guild):
    """Compara as trocas prováveis. A partir de quatro estrelas olha mais um turno."""
    quest = state.get("quest", {})
    if not enabled(guild, quest) or state["end"] or not state["enemy_hp"]:
        return None
    if state["enemy"] == "oni7":
        return RESCUE
    difficulty = level(quest)
    power = state["attack"] + state["strength"]
    attack = quest["stages"][quest["stage"]]["attack"]
    weights = forecast(state)
    total = sum(weights.values())

    def score(stance, turn, life, target, lookahead):
        value = 0
        for action, weight in weights.items():
            hit, damage = exchange(stance, action, power, attack)
            hit, damage, pinned = effects(state["enemy"], turn, hit, damage, attack, target)
            if hit >= target:
                outcome = -10  # O jogador pode finalizar mesmo em um nocaute simultâneo.
            elif damage >= life:
                outcome = 10
            else:
                outcome = damage / max(1, attack) - hit / max(1, power)
                if lookahead:
                    following = turn + 1 + int(pinned)
                    outcome += 0.6 * max(
                        score(other, following, life - damage, target - hit, False)
                        for other in options(state, difficulty, following, stance)
                    )
            value += weight * outcome
        return value / total

    turn = state["turn"]
    return max(
        options(state, difficulty, turn),
        key=lambda s: score(s, turn, state["hp"], state["enemy_hp"], difficulty >= 4),
    )


def effects(enemy, turn, hit, damage, attack, target):
    if enemy == "slayer5" and turn <= 2:
        hit = 0
    if enemy == "oni5" and damage:
        damage += 10
    pinned = enemy == "oni6" and damage > 0 and hit < target
    if pinned:
        damage += attack
    return hit, damage, pinned
