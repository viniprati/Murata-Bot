"""Catálogo de mensagens, permissões e sorteios de RPG."""

import json
import random
import re

from config import ROOT, TEST_GUILD_ID
from game import GameError, load_data, normalize, weighted_choice


def category_key(name):
    key = normalize(name).replace(" ", "-")
    # Os golpes usam "chama" e o guia usa "chamas".
    return "chamas" if key == "chama" else key


GUIDES = load_data("guias")
PARTIAL_BREATHS = load_data("respiracoes_parciais")
ORNAMENTS = load_data("ornamentos")
TECHNIQUES = {}
CATEGORIES = {}
BREATHS = {}
DEMON_ARTS = set()
for path in sorted((ROOT / "data" / "tecnicas").rglob("*.json")):
    group = json.loads(path.read_text(encoding="utf-8"))
    entries = group["commands"]
    for entry in entries.values():
        entry["requires"] = [*group.get("requires", ()), *entry.get("requires", ())]
    if duplicates := TECHNIQUES.keys() & entries.keys():
        raise ValueError(f"Comandos repetidos em {path}: {duplicates}")
    TECHNIQUES.update(entries)
    CATEGORIES[path.stem] = tuple(entries)
    if path.parent.name == "respiracoes":
        BREATHS[category_key(path.stem)] = path.stem
    elif path.parent.name == "demon_arts":
        DEMON_ARTS.add(path.stem)

ALIASES = {
    # Algumas séries começam sem o número, como soco, soco2 e soco3.
    **{
        key + "1": key
        for key in TECHNIQUES
        if not key[-1].isdigit() and key + "2" in TECHNIQUES and key + "1" not in TECHNIQUES
    },
    "chicote1": "chicote",
    "peixe1": "peixe",
    "fios-vermelho": "fios-vermelhos",
    "ru1": "rui1",
    "arma-sombria1": "arma-sombra",
    "arma-sombria2": "arma-sombra2",
    **{k.replace("hantengu", "hatengu"): k for k in CATEGORIES["hantengu"]},
    **{k.replace("gyutaro", "gyotaro"): k for k in CATEGORIES["gyutaro"]},
    **{k.replace("-raro", "-rara"): k for k in CATEGORIES["sorteios"] if k.endswith("-raro")},
    **{k.replace("chama", "chamas"): k for k in CATEGORIES["chama"]},
    **{k.replace("trovao-negro", "trovaonegro"): k for k in CATEGORIES["trovao-negro"]},
}
FAMILIES = {
    re.sub(r"\d+$", "", key) for key in TECHNIQUES.keys() | ALIASES.keys() if key[-1].isdigit()
}
FAMILIES -= TECHNIQUES.keys() | ALIASES.keys() | {"sentido", "marca", "demon"}


def check_access(entry, uid, roles, *, guild_id=None):
    if guild_id == TEST_GUILD_ID:
        return
    for rule in entry.get("requires", ()):
        if "users" in rule and str(uid) not in rule["users"]:
            raise GameError(rule.get("message", "Este comando é restrito."))
        if "roles" in rule and not any(int(r) in roles for r in rule["roles"]):
            raise GameError(
                rule.get("message", "Você não tem o cargo necessário para essa técnica.")
            )


def technique_text(entry, member):
    response = weighted_choice(entry["responses"])
    text = response["text"].replace("{autor}", member.mention).replace("{id}", str(member.id))
    for i, choices in enumerate(response.get("choices", ()), 1):
        text = text.replace(f"{{opcao{i}}}", random.choice(choices))
    return text


def technique_key(name):
    name = normalize(name).lstrip("!-")
    name = re.sub(r"\s+(?=\d+$)", "", name)
    name = re.sub(r"\s+", "-", name)
    return ALIASES.get(name, name)


def resolve_technique(name):
    name = technique_key(name)
    if name not in TECHNIQUES:
        raise GameError("Técnica desconhecida. Consulte `!tecnicas` ou `!guia`.")
    return TECHNIQUES[name]
