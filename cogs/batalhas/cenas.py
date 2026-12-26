"""Cenas dos comandos de RP para o combate solo da Night Vision."""

import re

from cogs.tecnicas.catalog import TECHNIQUES
from game import load_data

from .combat import MOVES, finisher

# URLs diretas das animações do catálogo.
GIFS = load_data("gifs_luta")
EFFECTS = "https://raw.githubusercontent.com/viniprati/Murata-Bot/main/data/efeitos_luta"
LINK = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")


def effect(key):
    if key.startswith(("trovao", "som")):
        return "raio"
    if key.startswith(("chama", "sol")):
        return "fogo"
    if key == "devorar" or MOVES.get(key, {}).get("resource") == "Energia":
        return "sangue"
    return "corte"


def animation(key):
    return GIFS.get(key) or f"{EFFECTS}/{effect(key)}.gif"


def scene(state, action, key, member, *, took_damage, prefix="!", move=None):
    """Só a narrativa do RP. Dano, custo e sucesso vêm da rodada já resolvida."""
    oni = state["resource"] == "Energia"
    name = {
        "atacar": "soco" if oni else "espada2",
        "defender": "defesa-rapida2",
        "desviar": "desvio1",
        "recuperar": "descansar" if oni else "respirar",
        "finalizar": finisher(state).lower(),
    }.get(action, key)
    responses = TECHNIQUES[name]["responses"]
    if action == "desviar":
        # O comando avulso sorteia falha, desvio parcial ou sucesso. A luta já decidiu.
        response = responses[0 if took_damage else 2]
        gif = animation("desvio-falha" if took_damage else "desvio")
    else:
        response = responses[0]
        gif = animation(name)

    lines = response["text"].splitlines()
    line = next((s for s in lines if "{autor}" in s), "")
    if action == "defender" and took_damage:
        line = "🛡️ - {autor} - Ergueu a [guarda]({gif}), mas o golpe atravessou a defesa!"

    # Quando a arte original é uma ilustração, mantenha-a acessível no nome da forma.
    def link(match):
        label, url = match.groups()
        if url == "{opcao1}":
            url = next((u for u in response["choices"][0] if "imgur.com/" in u), gif)
        if name in GIFS or not url.startswith("https://imgur.com/"):
            url = gif
        return f"[{label}](<{url}>)"

    line = LINK.sub(link, line).replace("{autor}", member.mention)
    description = next((s for s in lines if "📖" in s), "")
    parts = [lines[0].strip("*"), f"`{prefix}{key}`  {line}", description]
    if move:
        stats = [f"{move['cost']}K de {state['resource']}"]
        if "uses" in move:
            stats.append(f"Usos {state['used'][key]}/{move['uses']}")
        if move.get("cooldown"):
            stats.append(f"Recarga de {move['cooldown']} turnos")
        parts.append("➤ " + "  ·  ".join(stats))
    parts.append(lines[-1].strip("*"))
    return "**" + "\n".join(p for p in parts if p) + "**", gif
