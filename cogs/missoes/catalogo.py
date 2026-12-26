"""Monta o catálogo sem sortear inimigos, gastar itens ou abrir batalhas."""

from dataclasses import dataclass

import config
from game import GameError
from utils import role_ids

from .contratos import CONTRACTS
from .fluxo import check_route
from .regras import RANKS, available

MINIS = {k for k, route in RANKS.items() if any("-e" in npc for npc in route["enemies"])}
FILTERS = {
    "todas": "🌙 Todas as missões",
    "recomendadas": "⭐ Recomendadas",
    "gerais": "🌐 Gerais",
    "humanos": "⚔️ Caçadores",
    "onis": "🩸 Onis",
    "rank": "🎖️ Combate de rank",
    "duplas": "⛩️ Duas etapas",
    "mini": "👺 Mini-bosses",
    "diaria": "📅 Diárias",
    "semanal": "🌘 Semanais",
    "contratos": "📜 Contratos narrativos",
    "mundial": "🌍 Selos do chefe mundial",
}
DIFFICULTIES = ("Iniciante", "Fácil", "Moderada", "Difícil", "Extrema")


@dataclass(frozen=True)
class Mission:
    key: str
    title: str
    emoji: str
    goal: str
    requirement: str
    reward: str
    difficulty: int
    filters: tuple[str, ...]
    blocked: str = ""

    @property
    def stars(self):
        return "★" * self.difficulty + "☆" * (5 - self.difficulty)

    @property
    def receipt(self):
        if self.key in RANKS:
            return ("rank", RANKS[self.key]["name"])
        if self.key in CONTRACTS:
            return ("contrato", self.title)
        return None


def faction(roles):
    if config.ONI in roles:
        return "Onis"
    if config.HYBRID in roles:
        return "Híbrido • Caçadores"
    if config.HUMAN in roles:
        return "Caçadores"
    return "Sem afiliação"


def catalog(member, channel, data, bindings, now, busy, stats_ready):
    guild = member.guild.id
    test = config.in_test_mode(guild)
    roles = role_ids(member)
    entries = []

    def reason(key):
        if busy:
            return busy
        try:
            check_route(key, roles, guild, channel, bindings, data, now)
        except GameError as error:
            return str(error)
        if not stats_ready and not test:
            return "Peça à equipe para preencher Vida e Velocidade."
        return ""

    for key in available(roles, test):
        route = RANKS[key]
        side = "onis" if route["oni"] else "humanos"
        icon = "🩸" if route["oni"] else "⚔️"
        filters = ["rank", side]
        if key in MINIS:
            filters.append("mini")
            icon = "👺"
        if len(route["enemies"]) > 1:
            filters.append("duplas")
        if "oni7" in route["enemies"]:
            icon = "🛡️"
        entries.append(
            Mission(
                key,
                route["title"],
                icon,
                route["goal"],
                f"{'Oni' if route['oni'] else 'Caçador'} • {route['name']}",
                "+1 missão • pergaminho em 96+ no d100",
                route["difficulty"],
                tuple(filters),
                reason(key),
            )
        )

    for oni in [False, True] if test else [config.ONI in roles]:
        key = ("semanal-oni" if oni else "semanal-humano") if test else "semanal"
        entries.append(
            Mission(
                key,
                "Cerco à vila" if oni else "A vigília da vila",
                "🌘",
                ("Invada a vila" if oni else "Proteja a vila")
                + " e vença dois adversários com uma só escola.",
                f"Semanal • {'Oni' if oni else 'Caçador'} • Nv. 15",
                "5 a 16 tokens",
                4,
                ("semanal", "duplas", "onis" if oni else "humanos"),
                reason(key),
            )
        )
    entries.append(
        Mission(
            "diaria",
            "Desafio diário",
            "📅",
            "Pratique contra um adversário sorteado para o seu lado.",
            "Geral • Prática",
            "Treino sem prêmio de rank",
            1,
            ("gerais", "diaria"),
            reason("diaria"),
        )
    )
    if test:
        for key, story in CONTRACTS.items():
            entries.append(
                Mission(
                    key,
                    story.title,
                    story.emoji,
                    story.goal,
                    f"Geral • {story.kind}",
                    "Registro no mural",
                    2,
                    ("gerais", "contratos"),
                    busy,
                )
            )
    return entries


def recommended(entries, roles, data, wins):
    ranks = available(roles)
    side = "onis" if config.ONI in roles else "humanos"

    def priority(item):
        if item.key in ranks:
            return 0
        if "semanal" in item.filters and data["nivel"] >= 15:
            return 1
        if "rank" in item.filters:
            return 2
        return 3

    candidates = [
        m for m in entries if not m.blocked and (side in m.filters or "gerais" in m.filters)
    ]
    return sorted(candidates, key=lambda m: (priority(m), m.receipt in wins, m.difficulty))
