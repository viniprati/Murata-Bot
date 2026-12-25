"""Regras de ficha e inventário. Nenhuma dependência do Discord ou do banco."""

import json
import random
import re
import unicodedata
from urllib.parse import urlsplit

from config import CLASSES, HUMAN, HYBRID, ONI, ROOT, SLOT_ROLES, VIP_ROLES


class GameError(Exception):
    """Erro de uso que pode ser exibido ao jogador."""


def load_data(name):
    return json.loads((ROOT / "data" / f"{name}.json").read_text(encoding="utf-8"))


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFD", text.casefold().strip())
    return "".join(c for c in text if not unicodedata.combining(c))


def snowflake(value):
    if not re.fullmatch(r"[1-9][0-9]{14,18}", str(value)) or int(value) >= 2**63:
        raise GameError("ID inválido. Use o ID numérico do Discord.")
    return int(value)


def image_url(value: str) -> str:
    value = value.strip()
    if value.startswith("<") and value.endswith(">"):
        value = value[1:-1]
    try:
        parts = urlsplit(value)
        if (
            parts.scheme in ("https", "http")
            and parts.hostname
            and parts.username is None
            and parts.port != 0
            and not parts.netloc.endswith(":")
            and len(value) <= 2048
            and not re.search(r"[\s\x00-\x1f\x7f<>\\]", value)
        ):
            # A conversão também rejeita rótulos vazios ou longos demais no domínio.
            parts.hostname.encode("idna")
            return value
    except ValueError:
        pass
    raise GameError("Envie um link direto HTTP(S) de imagem ou GIF.")


def weighted_choice(options):
    return random.choices(options, weights=[o["weight"] for o in options], k=1)[0]


SKILLS = {int(k): v for k, v in load_data("habilidades").items()}
RANKS = load_data("progressao")
STATUS_ROLES = load_data("cargos_status")
STATS = ("Vida", "Velocidade", "Fôlego", "Energia", "Pontos", "PontosS", "Kills", "Sangue")
ROLLS = {
    "prodigio": "ProdRoll",
    "sentido": "SentidoRoll",
    "familia-humano": "FamRoll",
    "familia-oni": "FamOniRoll",
    "resp": "RespRoll",
    "demon": "KekkiRoll",
    "marca": "MarcaRoll",
    "marechi": "MarechiRoll",
}
INITIAL = {
    "ProdRoll": 2,
    "SentidoRoll": 3,
    "FamRoll": 3,
    "FamOniRoll": 3,
    "RespRoll": 3,
    "KekkiRoll": 3,
    "MarcaRoll": 1,
    "MarechiRoll": 2,
}
BASIC_ROLLS = ("ProdRoll", "SentidoRoll", "FamRoll", "FamOniRoll", "RespRoll", "KekkiRoll")
ITEMS = ("Timeskip", "HalfSkip", "SlotFam", "SlotRK", "StatusExtra")
DONATABLE = (*BASIC_ROLLS, "Timeskip", "HalfSkip", "SlotFam", "SlotRK")
DEFAULTS = {**dict.fromkeys((*STATS, *ITEMS), 0), **INITIAL}
VIP_BONUSES = {
    "akaza": (120, 3, 6, 6, 6, 6, 6),
    "tanjuro": (80, 2, 5, 5, 5, 5, 5),
    "rui": (50, 0, 3, 3, 3, 0, 3),
    "murata": (50, 0, 3, 3, 3, 3, 0),
}
ALIASES = {
    "ProdRoll": ["prod", "prodigio"],
    "SentidoRoll": ["sentido"],
    "FamRoll": ["fam", "familia", "familiahumano"],
    "FamOniRoll": ["famoni", "familiaoni", "famonirool"],
    "RespRoll": ["resp", "respiracao"],
    "KekkiRoll": ["kekki", "demon", "kekkijutsu"],
    "MarcaRoll": ["marca"],
    "MarechiRoll": ["marechi"],
    "Timeskip": ["ts", "time"],
    "HalfSkip": ["hs", "half"],
    "SlotFam": ["sf", "slotfamilia"],
    "SlotRK": ["srk", "slotresp", "slotkekki"],
    "StatusExtra": ["status"],
    "PontosS": ["pontossemanais"],
}


def field_name(text, allowed):
    key = re.sub(r"[-_ ]", "", normalize(text))
    for field in allowed:
        if key == normalize(field) or key in ALIASES.get(field, ()):
            return field
    raise GameError("Escolha um destes campos — " + ", ".join(allowed))


def skill_id(query):
    key = normalize(query)
    if key.isdecimal() and int(key) in SKILLS:
        return int(key)
    exact, partial = [], []
    for i, skill in SKILLS.items():
        name = normalize(skill["name"])
        if key == name or key in skill["aliases"]:
            exact.append(i)
        elif key and key in name:
            partial.append(i)
    matches = exact or partial
    if len(matches) != 1:
        raise GameError("Habilidade inexistente ou ambígua. Consulte os IDs em `!hablist`.")
    return matches[0]


def main_stats(roles):
    if ONI in roles:
        return ("Vida", "Velocidade", "Energia")
    if {HUMAN, HYBRID} & roles:
        return ("Vida", "Velocidade", "Fôlego")
    raise GameError("Para usar `all`, o membro precisa ser humano, híbrido ou oni.")


def character_class(roles):
    return next((role for role in reversed(CLASSES) if role in roles), None)


def adjust(player, fields, expression):
    match = re.fullmatch(r"([+-]?)\s*([0-9]{1,12})", expression.strip())
    if not match:
        raise GameError("Informe um inteiro ou um ajuste como `+5` ou `- 5`.")
    op, digits = match.groups()
    changes = {}
    for key in fields:
        value = int(digits)
        if op:
            value = player[key] + (value if op == "+" else -value)
        if value < 0:
            raise GameError(f"{key} ficaria negativo. Nenhum valor foi alterado.")
        changes[key] = value
    player.update(changes)
    return changes


def apply_vip(player, vip, remove=False):
    for field, amount in zip(("StatusExtra", *BASIC_ROLLS), VIP_BONUSES[vip], strict=True):
        player[field] = max(0, player[field] + (-amount if remove else amount))


def reset_player(player, roles):
    player.pop("UltimoRoll", None)
    player.update(DEFAULTS)
    for name, role in VIP_ROLES.items():
        if role in roles:
            apply_vip(player, name)


def spend(player, field, amount):
    if amount <= 0 or player[field] < amount:
        raise GameError(
            f"Quantidade inválida ou saldo insuficiente. Você tem {player[field]} de {field}."
        )
    player[field] -= amount


def use_item(player, roles, item, amount, *, free=False):
    if amount < 1 or (not free and amount > player[item]):
        raise GameError(f"Quantidade inválida. Você tem {player[item]} de {item}.")
    if item in SLOT_ROLES:
        if amount != 1 or (not free and SLOT_ROLES[item] in roles):
            raise GameError("Use um slot por vez e somente se ainda não tiver o cargo.")
        effect = "Uso de slot simulado." if free else f"Cargo <@&{SLOT_ROLES[item]}> recebido."
    elif item == "StatusExtra":
        valid = [r for r in RANKS if all(int(role) in roles for role in r["roles"])]
        if not valid:
            raise GameError("Você precisa de um cargo de progressão para usar Status Extra.")
        rank = max(reversed(valid), key=lambda r: r["limit"])
        fields = ("Vida", "Velocidade", "Energia" if rank["kind"] == "Oni" else "Fôlego")
        amount = min(amount, rank["limit"] - max(player[f] for f in fields))
        if amount <= 0:
            raise GameError(f"Você já atingiu o limite de {rank['limit']}K de {rank['name']}.")
        adjust(player, fields, f"+{amount}")
        effect = f"+{amount}K em {', '.join(fields)}. Limite de {rank['name']} — {rank['limit']}K."
    else:
        effect = "Treino pulado." if item == "Timeskip" else "Metade do treino pulada."
    if not free:
        spend(player, item, amount)
    return amount, effect
