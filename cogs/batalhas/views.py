import discord

from cogs.batalhas.combat import finisher, opponent
from cogs.batalhas.tatica import enabled, hint, plan
from cogs.missoes.regras import RANKS
from config import in_test_mode
from game import GameError
from utils import GameModal, GameView, embed, interaction_error

FORMS = {
    "tecnica": ("Usar uma técnica", [("move", "Comando (ex. agua1 ou soco)", True)]),
    "adicionar": (
        "Adicionar combatente",
        [
            ("name", "Menção, ID do jogador ou nome de NPC", True),
            ("maximum", "Vida máxima em K (obrigatória para NPC)", False),
            ("hp", "Vida atual em K", False),
        ],
    ),
    "remover": ("Remover combatente", [("slot", "Número do combatente", True)]),
    "vida": (
        "Alterar vida",
        [("slot", "Número do combatente", True), ("change", "Dano -30 ou cura +30", True)],
    ),
    "habilidade": (
        "Usar habilidade",
        [
            ("slot", "Número do combatente", True),
            ("name", "Habilidade", True),
            ("uses", "Usos máximos (no primeiro uso)", False),
            ("cooldown", "Recarga em turnos (0 a 9)", False),
            ("active", "Duração em turnos (0 a 9)", False),
        ],
    ),
}
BUTTONS = {
    "luta": [
        ("atacar", "⚔️", "Atacar", "primary"),
        ("tecnica", "✨", "Técnica", "primary"),
        ("defender", "🛡️", "Defender", "success"),
        ("desviar", "💨", "Desviar", "secondary"),
        ("fugir", "🏃", "Fugir", "danger"),
        ("recuperar", "💙", "Recuperar", "success"),
        ("habilidades", "🔮", "Habilidades", "secondary"),
        ("finalizar", "🏆", "Decapitar", "success"),
    ],
    "pvp": [
        ("adicionar", "➕", "Adicionar", "primary"),
        ("remover", "➖", "Remover", "secondary"),
        ("vida", "❤️", "Vida", "success"),
        ("habilidade", "🔮", "Habilidade", "primary"),
        ("proximo", "⏭️", "Próximo turno", "primary"),
        ("fim", "🏁", "Encerrar", "danger"),
    ],
}


def bar(current, maximum, color="🟩"):
    full = (current * 10 + maximum - 1) // maximum if maximum else 0
    return f"{color * full}{'⬛' * (10 - full)} **{current}/{maximum}K**"


def fight_embed(state, member):
    enemy = opponent(state)
    result = embed(
        state["end"] or f"⚔️ Batalha de missão • Rodada {state['turn']}", state["log"], 0x9D343E
    )
    result.add_field(
        name=member.display_name, value=bar(state["hp"], state["maximum"]), inline=False
    )
    result.add_field(
        name=state["resource"], value=bar(state["pool"], state["capacity"], "🟦"), inline=False
    )
    result.add_field(name=enemy["name"], value=bar(state["enemy_hp"], enemy["hp"]), inline=False)
    if q := state.get("quest"):
        note = f"Etapa **{q['stage'] + 1}/{len(q['stages'])}** • Dano base **{enemy['attack']}K**"
        if q["category"] == "semanal":
            note += f" • {enemy['tokens']} tokens • Escola **{q['school'] or 'livre até a primeira técnica'}**"
        if enemy["effects"]:
            note += "\n" + enemy["effects"]
        label = q["name"]
        if q["key"] in RANKS:
            route = RANKS[q["key"]]
            label = f"{route['title']}  •  {label}"
            if enabled(member.guild.id, q) and state["turn"] == 1 and not state["end"]:
                note = route["goal"] + "\n" + note
        result.add_field(name="📜 " + label, value=note, inline=False)
    if stance := plan(state, member.guild.id):
        result.add_field(
            name="👁️ Próxima ação  •  " + enemy["name"],
            value=hint(state, stance),
            inline=False,
        )
    if in_test_mode(member.guild.id):
        result.set_footer(
            text="Teste • Atributos zerados recebem valores temporários. Todas as técnicas usam a barra exibida."
        )
    else:
        result.set_footer(text="Night Vision • A batalha usa uma cópia da ficha")
    return result


def pvp_embed(state):
    turn = state["turn"]
    title = "🏁 PVP encerrado" if state["end"] else f"⚔️ PVP • Turno {turn}"
    info = "Use os botões para acompanhar a batalha."
    if state["limit"]:
        info = f"Limite de {state['limit']} turnos."
        if turn > state["limit"]:
            info += " ⏰ Tempo esgotado."
    result = embed(title, info)
    for slot, fighter in sorted(state["fighters"].items()):
        lines = [f"**{fighter['name']}**", bar(fighter["hp"], fighter["maximum"])]
        for name, skill in fighter["skills"].items():
            uses = f"{skill['limit'] - skill['used']}/{skill['limit']}" if skill["limit"] else "∞"
            lines.append(f"`{name}` · {uses} usos · ⏳ {skill['cooldown']} · ✨ {skill['active']}")
        result.add_field(name=f"Combatente {slot}", value="\n".join(lines), inline=False)
    result.set_footer(text="⏳ Recarga • ✨ Turnos ativos")
    return result


class PanelForm(GameModal):
    def __init__(self, cog, kind, action, revision):
        title, fields = FORMS[action]
        super().__init__(title=title, timeout=180)
        self.cog = cog
        self.kind = kind
        self.action = action
        self.revision = revision
        for key, label, required in fields:
            self.add_item(
                discord.ui.TextInput(label=label, custom_id=key, required=required, max_length=60)
            )

    async def on_submit(self, interaction):
        values = {field.custom_id: field.value.strip() for field in self.children}
        await self.cog.handle(interaction, self.kind, self.action, values, self.revision)


class BattleButton(
    discord.ui.DynamicItem[discord.ui.Button],
    template=r"murata:(luta|pvp):([a-z]+):([0-9]+)",
):
    """O ID leva a revisão que o jogador viu, inclusive após reiniciar o bot."""

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(item)

    async def callback(self, interaction):
        _, kind, action, revision = self.custom_id.split(":")
        cog = interaction.client.get_cog("Batalhas")
        try:
            await cog.handle(interaction, kind, action, revision=int(revision))
        except (GameError, discord.HTTPException) as error:
            # O discord.py não encaminha erros de DynamicItem para View.on_error.
            await interaction_error(interaction, error)


class BattleView(GameView):
    def __init__(self, cog, kind, state=None):
        # As mensagens antigas usam os IDs fixos, sem o número da revisão.
        super().__init__(timeout=None)
        self.kind = kind
        self.cog = cog
        for action, emoji, label, style in BUTTONS[kind]:
            if kind == "luta" and state is not None:
                if (action == "finalizar") != (state["enemy_hp"] == 0):
                    continue
                if action == "defender" and "quest" in state and state["enemy"] in ("oni5", "oni6"):
                    continue
                if action == "finalizar":
                    label = finisher(state)
                if action == "recuperar":
                    label = "Descansar" if state["resource"] == "Energia" else "Respirar"
            button = discord.ui.Button(
                label=label,
                emoji=emoji,
                style=discord.ButtonStyle[style],
                custom_id=f"murata:{kind}:{action}",
            )
            if state is None:
                button.callback = self.click
                self.add_item(button)
            else:
                button.custom_id += f":{state['revision']}"
                self.add_item(BattleButton(button))

    async def click(self, interaction):
        action = interaction.data["custom_id"].split(":")[-1]
        await self.cog.handle(interaction, self.kind, action)
