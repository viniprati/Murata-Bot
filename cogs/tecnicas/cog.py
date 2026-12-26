from discord.ext import commands

import config
from cogs.tecnicas.catalog import (
    ALIASES,
    FAMILIES,
    GUIDES,
    PARTIAL_BREATHS,
    TECHNIQUES,
    category_key,
    technique_key,
)
from game import normalize

from .views import catalog_embed, guide_embed, send_technique, technique_list


class Tecnicas(commands.Cog):
    @commands.command(aliases=["guias", *("guia-" + name for name in (*GUIDES, *PARTIAL_BREATHS))])
    async def guia(self, ctx, *, estilo: str = ""):
        """Mostra as formas e comandos de uma respiração ou arte."""
        name = ctx.invoked_with.lower()
        key = category_key(name[5:] if name.startswith("guia-") else estilo)
        if key in GUIDES or key in PARTIAL_BREATHS:
            result = guide_embed(key, ctx.author, ctx.prefix)
        else:
            result = catalog_embed(ctx.prefix, guides=True)
        await ctx.send(embed=result)

    @commands.command(aliases=["técnicas", "comandos"])
    async def tecnicas(self, ctx, *, categoria: str = ""):
        """Lista técnicas e ações por categoria ou termo."""
        key = category_key(categoria)
        result = technique_list(key, ctx.prefix) if key else catalog_embed(ctx.prefix)
        await ctx.send(embed=result)

    @commands.command(
        aliases=[*TECHNIQUES, *ALIASES, *sorted(FAMILIES), "lenda", "lendas", "técnica"]
    )
    async def tecnica(self, ctx, *, forma: str = ""):
        """Executa uma ação de RPG. Exemplo — -agua1 ou -agua 1."""
        name = normalize(ctx.invoked_with)
        if name == "tecnica":
            name = normalize(forma)
        elif name in ("lendas", "lenda"):
            name = "lenda-" + category_key(forma)
        elif name + "1" in ALIASES and forma.strip().isdecimal():
            name += forma.strip()
        elif name in FAMILIES:
            suffix = normalize(forma)
            if name == "desvio" and suffix.startswith("sentido"):
                suffix = "-" + suffix
            name += suffix
        if config.has_test_channel(ctx.guild.id):
            battles = ctx.bot.get_cog("Batalhas")
            extra = forma and name == normalize(ctx.invoked_with)
            if battles and not extra and await battles.play_technique(ctx, technique_key(name)):
                return
        await send_technique(ctx, name)


async def setup(bot):
    await bot.add_cog(Tecnicas())
