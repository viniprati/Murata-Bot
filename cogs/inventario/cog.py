import discord
from discord.ext import commands

import config
from game import (
    DONATABLE,
    ITEMS,
    ROLLS,
    GameError,
    field_name,
    load_data,
    normalize,
    spend,
    use_item,
    weighted_choice,
)
from utils import card, embed, profile_roles, update_role

TABLES = load_data("rolls")
ROLL_ALIASES = {
    "prod": "prodigio",
    "prodígio": "prodigio",
    "kekki": "demon",
    "kekkijutsu": "demon",
    "respiracao": "resp",
    "respiração": "resp",
    "familia": "familia-humano",
    "família": "familia-humano",
    "família-humano": "familia-humano",
    "família-oni": "familia-oni",
}


class Inventario(commands.Cog):
    @commands.command(name="rolls-iniciais", aliases=["rolls", *ROLLS, *ROLL_ALIASES])
    async def rolls(self, ctx, *, argumento: str = ""):
        """Mostra as chances iniciais ou sorteia um resultado da ficha."""
        trigger = ctx.invoked_with.lower()
        name = ROLL_ALIASES.get(trigger, normalize(trigger))
        if name == "marca" and argumento:
            from cogs.tecnicas.views import send_technique

            await send_technique(ctx, "marca-" + normalize(argumento))
            return
        if argumento:
            raise GameError(f"Use `{ctx.prefix}{trigger}` sem argumentos.")
        if name not in ROLLS:
            await ctx.send(embed=card(TABLES["rolls-iniciais"][0], ctx.author))
            return
        field = ROLLS[name]
        outcome = weighted_choice(TABLES[name])
        result = card(outcome, ctx.author)
        async with ctx.bot.db.session(
            ctx.guild.id, actor=ctx.author.id, command=ctx.invoked_with.lower()
        ) as db:
            player = await db.player(ctx.author.id)
            spend(player, field, 1)
            player["UltimoRoll"] = outcome
            await db.save(ctx.author.id, player)
        if name != "marca":
            result.add_field(name="Rolls restantes", value=f"{name} · {player[field]}")
        await ctx.send(embed=result)

    @commands.command(name="ultimo-roll", aliases=["ultimoroll"])
    async def ultimo_roll(self, ctx):
        """Recupera o último resultado sem consumir outro roll."""
        async with ctx.bot.db.session(ctx.guild.id) as db:
            saved = (await db.player(ctx.author.id)).get("UltimoRoll")
        if not saved:
            raise GameError("Você ainda não fez um roll nesta ficha.")
        await ctx.send("📜 Cópia do último resultado", embed=card(saved, ctx.author))

    @commands.command(ignore_extra=False)
    async def doar(self, ctx, item: str, membro: discord.Member, quantidade: str):
        """Doa rolls ou consumíveis. Aceita a quantidade all."""
        if membro.bot:
            raise GameError("Bots não podem receber doações.")
        field = field_name(item, DONATABLE)
        amount = await ctx.bot.db.donate(ctx.guild.id, ctx.author.id, membro.id, field, quantidade)
        await ctx.send(
            embed=embed(
                "🎁 Doação concluída",
                f"{ctx.author.mention} doou **{amount} × {field}** para {membro.mention}.",
            )
        )

    @commands.command(ignore_extra=False)
    async def usar(self, ctx, item: str, quantidade: int = 1):
        """Usa timeskip, halfskip, statusextra, slotfam ou slotrk."""
        field = field_name(item, ITEMS)
        async with ctx.bot.db.session(
            ctx.guild.id, actor=ctx.author.id, command=ctx.invoked_with.lower()
        ) as db:
            player = await db.player(ctx.author.id)
            amount, effect = use_item(player, profile_roles(ctx.author), field, quantidade)
            await db.save(ctx.author.id, player)
            if field in config.SLOT_ROLES:
                await update_role(ctx, ctx.author, config.SLOT_ROLES[field])
        await ctx.send(
            embed=embed(
                f"🎒 {amount} × {field}",
                f"{ctx.author.mention} • {effect}\nRestam **{player[field]}**.",
            )
        )


async def setup(bot):
    await bot.add_cog(Inventario())
