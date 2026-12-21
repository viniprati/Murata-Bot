import discord

from game import GameError
from utils import PANEL_DB_WAIT, OwnerView, embed, is_registrar


class ResetSkills(OwnerView):
    def __init__(self, ctx, member, scope, snapshot):
        super().__init__(ctx.author.id, timeout=90)
        self.guild_id = ctx.guild.id
        self.member = member
        self.scope = scope
        self.snapshot = snapshot
        self.db = ctx.bot.db

    @discord.ui.button(label="Confirmar reset", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction, button):
        if interaction.guild_id != self.guild_id or not is_registrar(interaction.user):
            raise GameError("Você precisa ser registrador neste servidor.")
        async with self.db.session(
            self.guild_id,
            actor=self.owner,
            command="resethab",
            admin=True,
            wait_timeout=PANEL_DB_WAIT,
        ) as db:
            if self.is_finished():
                raise GameError("A confirmação expirou.")
            await db.reset_skills(self.member.id, self.scope, self.snapshot)
        self.stop()
        result = embed(
            "Habilidades removidas",
            f"{self.member.mention} · {len(self.snapshot[1])} registros · por {interaction.user.mention}",
        )
        await interaction.response.edit_message(embed=result, view=None)

    @discord.ui.button(label="Cancelar")
    async def cancel(self, interaction, button):
        self.stop()
        await interaction.response.edit_message(embed=embed("Reset cancelado"), view=None)
