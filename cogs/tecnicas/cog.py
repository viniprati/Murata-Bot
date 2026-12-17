from discord.ext import commands

from cogs.tecnicas.catalog import (
    ALIASES,
    CATEGORIES,
    FAMILIES,
    GUIDES,
    TECHNIQUES,
)
from game import GameError, normalize
from utils import card, embed

from .views import send_technique


class Tecnicas(commands.Cog):
    @commands.command(aliases=["guias", *("guia-" + name for name in GUIDES)])
    async def guia(self, ctx, *, estilo: str = ""):
        """Mostra as formas e comandos de uma respiração ou arte."""
        name = ctx.invoked_with.lower()
        key = name[5:] if name.startswith("guia-") else normalize(estilo)
        if key == "chama":
            key = "chamas"
        if key not in GUIDES:
            await ctx.send(
                embed=embed(
                    "📖 Guias disponíveis",
                    "Use `-guia agua` ou escolha um tema.\n\n" + " · ".join(sorted(GUIDES)),
                )
            )
            return
        await ctx.send(embed=card(GUIDES[key], ctx.author))

    @commands.command(aliases=["técnicas", "comandos"])
    async def tecnicas(self, ctx, *, categoria: str = ""):
        """Lista técnicas e ações por categoria ou termo."""
        key = normalize(categoria).replace(" ", "-")
        if not key:
            result = embed(
                "📜 Catálogo de RPG",
                f"Use `!tecnicas agua` para ver os comandos. Há **{len(TECHNIQUES)}** entradas em **{len(CATEGORIES)}** categorias.\n\n"
                + " · ".join(sorted(CATEGORIES)),
            )
        else:
            names = CATEGORIES.get(key) or sorted(k for k in TECHNIQUES if key in k)
            if not names or len(names) > 100:
                raise GameError("Refine a busca ou confira as categorias em `!tecnicas`.")
            result = embed("📜 Comandos de RPG", " · ".join(f"`-{name}`" for name in names))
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
            name = "lenda-" + normalize(forma)
        elif name in FAMILIES:
            suffix = normalize(forma)
            if name == "desvio" and suffix.startswith("sentido"):
                suffix = "-" + suffix
            name += suffix
        await send_technique(ctx, name)


async def setup(bot):
    await bot.add_cog(Tecnicas())
