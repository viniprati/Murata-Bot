import discord

from cogs.tecnicas.catalog import (
    ORNAMENTS,
    check_access,
    resolve_technique,
    technique_text,
)
from game import GameError
from utils import OwnerView, role_ids


class OrnamentView(OwnerView):
    def __init__(self, owner, entry):
        super().__init__(owner)
        self.entry = entry
        data = entry["button"]
        button = discord.ui.Button(label=data["label"], style=discord.ButtonStyle[data["style"]])
        button.callback = self.activate
        self.add_item(button)

    async def activate(self, interaction):
        check_access(self.entry, interaction.user.id, role_ids(interaction.user))
        if self.is_finished():
            raise GameError("Este ornamento já foi ativado.")
        self.stop()
        text = ORNAMENTS[self.entry["button"]["key"]].replace("{autor}", interaction.user.mention)
        await interaction.response.edit_message(view=None)
        await interaction.followup.send(text, allowed_mentions=discord.AllowedMentions.none())


async def send_technique(ctx, name):
    entry = resolve_technique(name)
    check_access(entry, ctx.author.id, role_ids(ctx.author))
    view = OrnamentView(ctx.author.id, entry) if "button" in entry else None
    await ctx.send(technique_text(entry, ctx.author), view=view)
