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
from utils import card, embed, profile_roles, require_embed, role_session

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
            from cogs.tecnicas.catalog import category_key
            from cogs.tecnicas.views import send_technique

            await send_technique(ctx, "marca-" + category_key(argumento))
            return
        if argumento:
            raise GameError(f"Use `{ctx.prefix}{trigger}` sem argumentos.")
        if name not in ROLLS:
            await ctx.send(embed=card(TABLES["rolls-iniciais"][0], ctx.author))
            return
        require_embed(ctx)
        field = ROLLS[name]
        outcome = weighted_choice(TABLES[name])
        result = card(outcome, ctx.author)
        free = config.has_test_channel(ctx.guild.id)
        async with ctx.bot.db.session(
            ctx.guild.id, actor=ctx.author.id, command=ctx.invoked_with.lower()
        ) as db:
            player = await db.player(ctx.author.id)
            if not free:
                spend(player, field, 1)
            player["UltimoRoll"] = outcome
            await db.save(ctx.author.id, player)
        if free:
            result.set_footer(text="🧪 Teste • sorteios ilimitados")
        elif name != "marca":
            result.add_field(name="Rolls restantes", value=f"{name} · {player[field]}")
        try:
            await ctx.send(embed=result)
        except discord.HTTPException as error:
            raise GameError(
                "O roll foi salvo, mas não consegui exibir o resultado. "
                "Use `!ultimo-roll` para consultá-lo sem gastar outro."
            ) from error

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
        require_embed(ctx)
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
        require_embed(ctx)
        field = field_name(item, ITEMS)
        free = config.has_test_channel(ctx.guild.id)

        async def consume(db, roles):
            player = await db.player(ctx.author.id)
            amount, effect = use_item(player, roles, field, quantidade, free=free)
            await db.save(ctx.author.id, player)
            return amount, effect, player[field]

        if field in config.SLOT_ROLES and not free:
            # Evita consultar o Discord sem saldo. A transação confere o saldo novamente.
            async with ctx.bot.db.session(ctx.guild.id) as db:
                player = await db.player(ctx.author.id)
                if quantidade != 1 or player[field] < 1:
                    raise GameError(f"Use um slot por vez. Você tem {player[field]} de {field}.")
            async with role_session(ctx, ctx.author, config.SLOT_ROLES[field]) as (db, roles):
                amount, effect, remaining = await consume(db, roles)
                if config.in_test_mode(ctx.guild.id):
                    effect = "Uso de slot simulado. Nenhum cargo do Discord foi alterado."
        else:
            async with ctx.bot.db.session(
                ctx.guild.id, actor=ctx.author.id, command=ctx.invoked_with.lower()
            ) as db:
                amount, effect, remaining = await consume(db, profile_roles(ctx.author))
        balance = "🧪 Teste • uso ilimitado." if free else f"Restam **{remaining}**."
        await ctx.send(
            embed=embed(
                f"🎒 {amount} × {field}",
                f"{ctx.author.mention} • {effect}\n{balance}",
            )
        )


async def setup(bot):
    await bot.add_cog(Inventario())
