from discord.ext import commands

from utils import require_embed

from .views import HelpView


class Ajuda(commands.Cog):
    @commands.command(aliases=["help", "murata"])
    async def ajuda(self, ctx, *, assunto: str = ""):
        """Abre o guia do bot ou uma seção específica, como !ajuda missoes."""
        require_embed(ctx)
        await HelpView(ctx).send(ctx, assunto)


async def setup(bot):
    await bot.add_cog(Ajuda())
