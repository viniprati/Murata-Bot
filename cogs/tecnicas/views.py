import discord

from cogs.tecnicas.catalog import (
    BREATHS,
    CATEGORIES,
    DEMON_ARTS,
    GUIDES,
    ORNAMENTS,
    TECHNIQUES,
    check_access,
    resolve_technique,
    technique_text,
)
from game import GameError
from utils import OwnerView, card, embed, role_ids


def catalog_embed(prefix, *, guides=False):
    if guides:
        command = "guia"
        title = "📖 Guias disponíveis"
        intro = f"Escolha uma respiração abaixo ou consulte uma arte com `{prefix}guia akaza`."
        arts = GUIDES.keys() - BREATHS.keys()
    else:
        command = "tecnicas"
        title = "📜 Técnicas e ações"
        intro = (
            f"**{len(TECHNIQUES)} comandos** em **{len(CATEGORIES)} categorias**. "
            f"Use `{prefix}guia agua` para ver as formas por função."
        )
        arts = DEMON_ARTS

    rows = []
    for style, category in sorted(BREATHS.items()):
        if guides and style not in GUIDES:
            continue
        emoji = GUIDES.get(style, {}).get("emoji", "⚔️")
        count = len(CATEGORIES[category])
        rows.append(f"{emoji}  `{prefix}{command} {style}`  ·  {count} técnicas")
    result = embed(title, intro + "\n\n**Respirações**\n" + "\n".join(rows))
    result.add_field(name="Artes demoníacas", value=" · ".join(sorted(arts)), inline=False)
    if not guides:
        other = CATEGORIES.keys() - set(BREATHS.values()) - arts
        result.add_field(name="Outras ações", value=" · ".join(sorted(other)), inline=False)
    return result


def guide_embed(style, member, prefix):
    data = GUIDES[style]
    result = card(data, member)
    if style in BREATHS:
        count = len(CATEGORIES[BREATHS[style]])
        result.description = (
            f"`{prefix}guia {style}`  ·  **{count} técnicas**\n\n{result.description}"
        )
        emoji = discord.PartialEmoji.from_str(data["emoji"])
        if emoji.is_custom_emoji():
            result.set_thumbnail(url=emoji.url)
        else:
            result.title = f"{emoji} {result.title}"
    return result


def technique_list(style, prefix):
    category = BREATHS.get(style, style)
    names = CATEGORIES.get(category) or sorted(k for k in TECHNIQUES if style in k)
    if not names or len(names) > 100:
        raise GameError("Refine a busca ou confira as categorias em `!tecnicas`.")
    commands = " · ".join(f"`{prefix}{name}`" for name in names)
    if style in BREATHS and style in GUIDES:
        data = GUIDES[style]
        return embed(
            data["title"],
            f"{data['emoji']}  **{len(names)} técnicas**  ·  `{prefix}guia {style}`\n\n{commands}",
            color=int(data["color"].lstrip("#"), 16),
        )
    return embed("📜 Comandos de RPG", commands)


class OrnamentView(OwnerView):
    def __init__(self, owner, entry):
        super().__init__(owner)
        self.entry = entry
        data = entry["button"]
        button = discord.ui.Button(label=data["label"], style=discord.ButtonStyle[data["style"]])
        button.callback = self.activate
        self.add_item(button)

    async def activate(self, interaction):
        member = interaction.user
        check_access(self.entry, member.id, role_ids(member), guild_id=member.guild.id)
        if self.is_finished():
            raise GameError("Este ornamento já foi ativado.")
        self.stop()
        text = ORNAMENTS[self.entry["button"]["key"]].replace("{autor}", interaction.user.mention)
        await interaction.response.edit_message(view=None)
        await interaction.followup.send(text, allowed_mentions=discord.AllowedMentions.none())


async def send_technique(ctx, name):
    entry = resolve_technique(name)
    check_access(entry, ctx.author.id, role_ids(ctx.author), guild_id=ctx.guild.id)
    view = OrnamentView(ctx.author.id, entry) if "button" in entry else None
    await ctx.send(technique_text(entry, ctx.author), view=view)
