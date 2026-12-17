import discord
from discord.ext import commands

import config
from game import (
    GameError,
    image_url,
    normalize,
)
from utils import allowed, embed, profile_roles, role_ids

from .views import ProfileView


class Ficha(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_member_update(self, before, after):
        if after.bot or not allowed(after.guild.id) or before.roles == after.roles:
            return
        async with self.bot.db.session(after.guild.id) as db:
            if await db.character(after.id) is not None:
                await db.sync_roles(after.id, role_ids(after))

    @commands.command()
    async def familias(self, ctx):
        """Lista os nomes disponíveis para !setfamilia."""
        async with self.bot.db.session(ctx.guild.id) as db:
            names = await db.families()
        await ctx.send(embed=embed("Famílias disponíveis", " · ".join(names)))

    @commands.command(
        aliases=["st", "inventario", "inventário", "inv", "itens", "habilidades", "invhab"]
    )
    async def status(self, ctx, membro: discord.Member = None):
        """Abre a ficha, os itens e as habilidades de um membro."""
        name = normalize(ctx.invoked_with)
        section = (
            "status"
            if name in ("status", "st")
            else "habilidades"
            if name in ("habilidades", "invhab")
            else "itens"
        )
        view = ProfileView(ctx, membro or ctx.author)
        await ctx.send(embed=await view.page(section), view=view)

    @commands.command(aliases=["imagem", "imagem-status", "setimagem", "aparencia", "aparência"])
    async def imagemstatus(self, ctx, url: str = ""):
        """Atualiza a imagem da classe atual com um link direto ou anexo."""
        if ctx.message.attachments:
            attachment = ctx.message.attachments[0]
            if not (attachment.content_type or "").startswith("image/"):
                raise GameError("O anexo precisa ser uma imagem ou GIF.")
            url = attachment.url
        link = image_url(url)
        roles = profile_roles(ctx.author)
        pictures = {entry[1] for role, entry in config.CLASSES.items() if role in roles}
        if not pictures:
            raise GameError("É preciso ter um cargo de classe para atualizar a imagem.")
        async with ctx.bot.db.session(ctx.guild.id) as db:
            player = await db.player(ctx.author.id)
            player.update(dict.fromkeys(pictures, link))
            await db.save(ctx.author.id, player)
        await ctx.send(
            embed=embed("Imagem da ficha atualizada", ctx.author.mention).set_image(url=link)
        )

    @commands.command(aliases=["top", "rank", "ranking", "lb"])
    async def leaderboard(self, ctx):
        """Mostra os dez membros com mais pontos."""
        async with ctx.bot.db.session(ctx.guild.id) as db:
            ranking = await db.ranking()
        lines = [f"**{i}º** <@{uid}> · {score} pontos" for i, (uid, score) in enumerate(ranking, 1)]
        await ctx.send(
            embed=embed(
                "🏆 Ranking • Top 10", "\n".join(lines) or "Ainda não há pontuação.", 0xECC440
            )
        )


async def setup(bot):
    await bot.add_cog(Ficha(bot))
