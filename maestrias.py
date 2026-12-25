"""Maestrias registradas pela equipe. Os valores de combate usam milhares."""

import re

import config
from game import GameError, load_data, normalize

MASTERIES = load_data("maestrias")
ALIASES = {
    "douma": "doma",
    "gyotaro": "gyutaro",
    "hatengu": "hantengu",
    "chamas": "chama",
    "lua-superior-1": "lua-superior",
}


def mastery_id(text):
    key = normalize(text).replace(" ", "-")
    key = ALIASES.get(key, key)
    if key in MASTERIES:
        return key
    if key == "lua":
        raise GameError("Escolha `lua-hashira` ou `lua-superior`.")
    for name, school in MASTERIES.items():
        if normalize(school["name"].split(" · ")[0]) == normalize(text):
            return name
    raise GameError("Escola desconhecida. Consulte `!maestrias`.")


def active_level(key, level, roles, guild_id):
    school = MASTERIES[key]
    if (
        "exclusive" in school
        and not config.in_test_mode(guild_id)
        and int(school["exclusive"]) not in roles
    ):
        return min(level, len(school["upgrades"]) - 1)
    return level


BY_COMMAND = {}
for school, record in MASTERIES.items():
    for upgrade in record["upgrades"]:
        for command in upgrade["commands"]:
            if command != "*":
                BY_COMMAND.setdefault(command, set()).add(school)


def technique_schools(name):
    base = re.sub(r"\d+$", "", name)
    if base == "lua":
        return ("lua-hashira", "lua-superior")
    return (base,) if base in MASTERIES else tuple(sorted(BY_COMMAND.get(name, ())))


# Somente efeitos que o modelo de ataque individual de !luta consegue representar.
# A chave é o comando, seguida do primeiro nível que concede o efeito.
ATTACKS = {
    "trovao-negro1": (1, {"bonus": 10, "unblockable": True}),
    "trovao-negro3": (3, {"blocked_percent": 50}),
    "doma1": (1, {"bonus": 10}),
    "akaza3": (3, {"unblockable": True, "extra_use": 1}),
    "nakime4": (4, {"bonus": 10}),
    "hantengu6": (5, {"unblockable": True}),
    "gyutaro5": (6, {"first_dodge_percent": 75}),
    "gyokko1": (1, {"bonus": 10}),
    "hairo3": (2, {"bonus": 10, "unblockable": True}),
    "sol2": (2, {"bonus": 10}),
    "pedra1": (1, {"bonus": 20}),
    "pedra5": (4, {"dodged_percent": 50}),
    "vento1": (1, {"unblockable": True}),
    "vento2": (2, {"unblockable": True, "bonus": 10}),
    "vento3": (3, {"unblockable": True}),
    "vento9": (6, {"dodged_percent": 85}),
    "agua1": (1, {"unavoidable": True}),
    "agua2": (2, {"unblockable": True, "bonus": 10}),
    "agua3": (3, {"damage": 70, "blocked_percent": 50}),
    "agua6": (4, {"unblockable": True}),
    "nevoa1": (1, {"unblockable": True, "bonus": 10}),
    "nevoa5": (4, {"unblockable": True}),
    "serpente1": (2, {"unblockable": True, "bonus": 10}),
    "trovao1": (1, {"unblockable": True, "bonus": 10}),
    "trovao2": (2, {"damage": 70}),
    "trovao7": (4, {"bonus": 50}),
    "amor1": (1, {"bonus": 10}),
    "amor4": (4, {"damage": 120}),
    "chama1": (1, {"unblockable": True, "bonus": 10}),
    "chama2": (2, {"unavoidable": True}),
    "chama9": (5, {"double_at_40": True}),
    "som2": (2, {"bonus": 10}),
    "fera1": (1, {"unblockable": True, "bonus": 10}),
    "fera2": (2, {"unblockable": True}),
    "flor1": (1, {"bonus": 10}),
    "flor2": (2, {"reduce_cooldown": 1}),
}


def upgraded_moves(moves, levels, roles, guild_id):
    if not levels:
        return moves
    active = {key: active_level(key, n, roles, guild_id) for key, n in levels.items()}
    result = moves.copy()
    for name, base in moves.items():
        schools = technique_schools(name)
        level = max((active.get(s, 0) for s in schools), default=0)
        if not level:
            continue
        move = base.copy()
        if "sol" in schools and move["resource"] == "Fôlego":
            move["cost"] = (move["cost"] + 1) // 2
        if name == "lua1":
            move["damage"] = 60
        if "gyutaro" in schools and level >= 6 and 1169778650732822530 in roles:
            move["damage"] += 10
        if name in ATTACKS:
            required, effects = ATTACKS[name]
            if level >= required:
                move.update(effects)
                move["damage"] += move.pop("bonus", 0)
                if "uses" in move:
                    move["uses"] += move.pop("extra_use", 0)
                if "cooldown" in move:
                    move["cooldown"] = max(0, move["cooldown"] - move.pop("reduce_cooldown", 0))
        result[name] = move
    return result
