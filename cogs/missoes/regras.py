"""Regras de acesso e sorteio. A configuração de NPCs usa milhares de pontos."""

import random
import re

import config
from cogs.tecnicas.catalog import BREATHS, CATEGORIES, DEMON_ARTS, TECHNIQUES
from game import BASIC_ROLLS, GameError, load_data, normalize, weighted_choice

RULES = load_data("missoes")
RANKS = RULES["ranks"]
HASHIRA = int(RANKS["hashira1"]["role"])
UPPER = int(RANKS["superior1"]["role"])
LOWER = int(RANKS["inferior1"]["role"])
NARRATOR = int(RULES["narrator"])
MYTHICAL = set(map(int, RULES["mythical_roles"]))
RACES = {config.HUMAN, config.HYBRID, config.ONI}
SCHOOLS = {
    cmd: school for school in set(BREATHS.values()) | DEMON_ARTS for cmd in CATEGORIES[school]
}
# Alguns golpes de sangue estão no catálogo de ações gerais.
for cmd in TECHNIQUES:
    match = re.fullmatch(r"(tamayo|yushiro|enmu|tambor)\d+", cmd)
    if match:
        SCHOOLS[cmd] = match[1]


def available(roles, test=False):
    if test:
        return list(RANKS)
    if config.ONI in roles:
        group = "superior" if UPPER in roles else "inferior" if LOWER in roles else "oni"
        return [group + "1", group + "2"]
    if not roles & {config.HUMAN, config.HYBRID}:
        return []
    if HASHIRA in roles:
        return ["hashira1", "hashira2"]
    # Se um cargo anterior ficou para trás, vale apenas o posto mais alto.
    return [k for k, r in RANKS.items() if not r["oni"] and int(r["role"]) in roles][-1:]


def destinations(key, bindings, guild_id):
    if guild_id in config.EXCLUSIVE_CHANNELS:
        return {config.EXCLUSIVE_CHANNELS[guild_id]}
    if key == "boss":
        return set(map(int, RULES["boss_channels"])) | bindings.get(key, set())
    if key in bindings:
        return bindings[key]
    value = RANKS.get(key, {}).get("channel")
    return {int(value)} if value else set()


def require_place(key, channel, bindings, guild_id):
    places = destinations(key, bindings, guild_id)
    if key == "semanal" and not places:
        category = getattr(channel, "category", None)
        words = re.sub(r"[^a-z]+", " ", normalize(getattr(category, "name", ""))).strip()
        if words != "missao semanal":
            raise GameError("Inicie na categoria **Missão Semanal**.")
        return
    if not places:
        raise GameError(
            f"Falta o canal desta missão. A equipe pode usar `!canalmissao {key}` no local."
        )
    if channel.id not in places:
        raise GameError("Vá para " + " ou ".join(f"<#{c}>" for c in sorted(places)) + ".")


def check_time(data, field, now, test):
    if not test and data[field] > now:
        raise GameError(f"Você poderá repetir essa atividade <t:{data[field]}:R>.")


def rank_stages(key, enemies):
    hints = {
        "oni7": "Vença em até três turnos para salvar o inocente.",
        "slayer5": "O ex-Hashira bloqueia seus dois primeiros turnos. Defenda ou desvie.",
        "oni5": "Defesa comum ineficaz. Garras causam 10K de sangramento adicional ao acertar.",
        "oni6": "Defesa comum ineficaz. As teias imobilizam por um turno ao acertar.",
    }
    return [
        dict(enemy=code, **enemies[code], tokens=0, effects=hints.get(code, ""))
        for code in RANKS[key]["enemies"]
    ]


def weekly_stages(oni, roles, count):
    bonus = 25 * count + (100 if MYTHICAL & roles else 0)
    group = "oni" if oni else "humano"
    stages = []
    for i, stats in enumerate(("weekly_first", "weekly_final"), 1):
        table = TECHNIQUES[f"semanal-{group}{i}"]["responses"]
        roll = weighted_choice(table)
        tier = table.index(roll)
        rarity = ("Comum", "Incomum", "Raro", "Lendário", "Mítico")[tier]
        name = random.choice(roll.get("choices", [["Sol"]])[0])
        hp, damage = RULES[stats][tier]
        effects = []
        if bonus:
            effects.append(f"+{bonus}K de vida pelas habilidades e escolas")
        if i == 2 and ((oni and UPPER in roles) or (not oni and HASHIRA in roles)):
            effects.append(
                "Marca de nascença, Mundo Transparente e Lâmina Carmesim"
                if oni
                else "Olhos Arco-Íris, Sede de Sangue e Presença Aterrorizante"
            )
        stages.append(
            {
                "enemy": f"semanal{i}",
                "name": f"{name} • {rarity}",
                "hp": hp + bonus,
                "attack": damage - (10 if tier == 4 else 0),
                "tokens": i * (tier + 1),
                "effects": " · ".join(effects),
            }
        )
    return stages


def add_stats(player, oni, value):
    for stat in ("Vida", "Velocidade", "Energia" if oni else "Fôlego"):
        player[stat] += value


def add_rolls(player, amount, prodigy=None):
    for field in BASIC_ROLLS:
        player[field] += prodigy if field == "ProdRoll" and prodigy is not None else amount


def add_completions(player, data, oni, number=1):
    before = data["concluidas"]
    data["concluidas"] += number
    milestones = data["concluidas"] // 25 - before // 25
    if milestones:
        add_stats(player, oni, 50 * milestones)
        add_rolls(player, 2 * milestones, milestones)
        return f" • Marco de 25! +{50 * milestones}K nos atributos, +{2 * milestones} rolls all ({milestones} de prodígio)."
    return ""
