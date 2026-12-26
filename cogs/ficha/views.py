from contextlib import suppress

import discord

import config
from cogs.missoes.views import summary
from equipamentos import EQUIPMENT, styles
from game import (
    ITEMS,
    ROLLS,
    SKILLS,
    STATUS_ROLES,
    GameError,
    character_class,
    image_url,
)
from maestrias import MASTERIES
from utils import PANEL_DB_WAIT, OwnerView, embed, role_ids

from .cadastro import identity

SECTIONS = {"status": "📋 Status", "habilidades": "🔮 Habilidades", "itens": "🎒 Itens"}
ROLE_LABELS = {
    "forca": "Força",
    "reflexo": "Reflexo",
    "controle": "Controle",
    "regen": "Regeneração",
}


def render(
    member,
    player,
    skills,
    section,
    affiliations=None,
    *,
    profile=None,
    equipment=None,
    automatic=(),
    levels=None,
    progress=None,
    loot=(),
):
    roles = role_ids(member)
    kind = character_class(roles)
    label, picture, ranking = config.CLASSES.get(kind, ("Sem classe", "Apa", "rankhum"))
    if kind is None and config.has_test_channel(member.guild.id):
        label = "Teste livre · Caçador ou Oni"
    result = embed(f"{SECTIONS[section]} • {member.display_name}", f"{member.mention} · {label}")
    if config.has_test_channel(member.guild.id):
        result.set_footer(
            text="🧪 Ficha de teste • qualquer participante pode alterar os dados deste teste"
        )
    result.set_thumbnail(url=member.display_avatar.url)
    if profile:
        result.description += "\n" + identity(profile)
        if profile["imagem"]:
            result.set_image(url=profile["imagem"])
    equipment = equipment or {}
    gear = [
        EQUIPMENT[k]["name"] + (" · equipado" if active else "") for k, active in equipment.items()
    ]
    if player.get(picture):
        # Fichas antigas podem conter "0" ou "nil" no lugar de uma aparência.
        with suppress(GameError):
            result.set_image(url=image_url(player[picture]))
    if player.get("Cor"):
        with suppress(ValueError):
            color = int(player["Cor"].removeprefix("#"), 16)
            if 0 <= color <= 0xFFFFFF:
                result.color = color
    if section == "itens":
        rolls = [f"{name.capitalize()} · **{player[key]}**" for name, key in ROLLS.items()]
        items = [f"{name} · **{player[name]}**" for name in ITEMS]
        if loot:
            result.add_field(
                name="Espólios e vales"
                if config.has_test_channel(member.guild.id)
                else "Espólios de boss",
                value=" · ".join(f"{name} ×{qty}" for name, qty in loot)[:1024],
                inline=False,
            )
        result.add_field(name="🎲 Rolls", value="\n".join(rolls))
        result.add_field(name="Consumíveis", value="\n".join(items))
        result.add_field(name="Equipamentos", value="\n".join(gear) or "Nenhum", inline=False)
    elif section == "habilidades":
        if automatic:
            result.add_field(
                name="Pelo cargo",
                value="\n".join(SKILLS[k]["name"] for k in automatic),
                inline=False,
            )
        for extra in (False, True):
            names = [
                f"{s['emoji']} `{i}` {s['name']}"
                for i in skills
                if i not in automatic and (s := SKILLS[i])["extra"] == extra
            ]
            result.add_field(
                name="Extras" if extra else f"Slots • {len(names)}/3",
                value="\n".join(names) or "Nenhuma",
                inline=False,
            )
        if levels:
            lines = [
                f"{MASTERIES[k]['name']} · {level}/{len(MASTERIES[k]['upgrades'])}"
                for k, level in levels.items()
            ]
            result.add_field(name="Maestrias", value="\n".join(lines), inline=False)
    else:
        fields = ["Vida", "Velocidade"]
        if kind not in (config.ONI, config.MUZAN):
            fields.append("Fôlego")
        if kind in (None, config.ONI, config.MUZAN):
            fields.append("Energia")
        for field in fields:
            value = 10000 if kind == config.MUZAN else player[field]
            result.add_field(name=field, value=f"{value}K")
        if kind != config.MUZAN:
            for key, name in (
                ("Pontos", "Pontos"),
                ("PontosS", "Pontos semanais"),
                ("Kills", "Kills"),
            ):
                result.add_field(name=name, value=str(player[key]))
            if kind in (None, config.ONI, config.HYBRID):
                result.add_field(name="Sangue", value=f"{player['Sangue']}%")

        def mentions(key):
            return " ".join(f"<@&{r}>" for r in STATUS_ROLES[key] if int(r) in roles) or "Nenhum"

        result.add_field(name="Rank", value=mentions(ranking), inline=False)
        if progress is not None:
            result.add_field(name="📜 Missões • !missoes", value=summary(progress), inline=False)
        result.add_field(name="Equipamentos", value="\n".join(gear) or "Nenhum", inline=False)
        result.add_field(name="Estilo de luta", value=styles(roles))
        for key, name in ROLE_LABELS.items():
            if key == "controle" and kind in (config.ONI, config.MUZAN):
                continue
            if key == "regen" and kind not in (config.ONI, config.HYBRID, config.STUDENT):
                continue
            result.add_field(name=name, value=mentions(key))
        for key, label in (
            ("familias", "Famílias"),
            ("respiracoes", "Respirações"),
            ("kekkijutsus", "Kekkijutsus"),
            ("vips", "VIPs"),
        ):
            if affiliations and affiliations[key]:
                result.add_field(
                    name=label,
                    value=" · ".join(name.replace("-", " ").title() for name in affiliations[key]),
                    inline=False,
                )
        if profile and profile["historia"]:
            result.add_field(name="História", value=profile["historia"], inline=False)
    return result


class ProfileView(OwnerView):
    def __init__(self, ctx, member):
        super().__init__(ctx.author.id)
        self.member = member
        self.db = ctx.bot.db
        for section, title in SECTIONS.items():
            emoji, label = title.split()
            button = discord.ui.Button(label=label, emoji=emoji, custom_id=section)
            button.callback = self.navigate
            self.add_item(button)

    async def page(self, section, *, wait_timeout=None):
        member = self.member.guild.get_member(self.member.id) or self.member
        links = None
        async with self.db.session(self.member.guild.id, wait_timeout=wait_timeout) as db:
            await db.sync_roles(member.id, role_ids(member))
            profile = await db.profile(member.id)
            equipment = await db.equipment(member.id) if section != "habilidades" else {}
            levels = await db.masteries(member.id) if section == "habilidades" else {}
            automatic = await db.automatic_skills(member.id) if section == "habilidades" else []
            if section == "status":
                links = await db.affiliations(member.id)
            player = await db.player(self.member.id)
            progress = await db.progress(member.id) if section == "status" else None
            loot = await db.loot(member.id) if section == "itens" else ()
            skills = await db.skills(member.id) if section == "habilidades" else []
        for button in self.children:
            button.style = (
                discord.ButtonStyle.primary
                if button.custom_id == section
                else discord.ButtonStyle.secondary
            )
        return render(
            member,
            player,
            skills,
            section,
            links,
            profile=profile,
            equipment=equipment,
            automatic=automatic,
            levels=levels,
            progress=progress,
            loot=loot,
        )

    async def navigate(self, interaction):
        section = interaction.data["custom_id"]
        result = await self.page(section, wait_timeout=PANEL_DB_WAIT)
        await interaction.response.edit_message(embed=result, view=self)
