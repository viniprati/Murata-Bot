import discord
from discord.ext import commands

from config import VIP_ROLES, has_test_channel, in_test_mode
from game import (
    BASIC_ROLLS,
    INITIAL,
    ITEMS,
    STATS,
    GameError,
    adjust,
    apply_vip,
    field_name,
    main_stats,
    normalize,
    reset_player,
)
from utils import (
    guild_owner,
    guild_permission,
    profile_roles,
    registrar_only,
    report,
    role_ids,
    role_session,
)

from .historico import audit_page, transactions_page


class Administracao(commands.Cog):
    @commands.command(aliases=["addroll", "setinv"], usage="@membro campo [+/−] valor")
    @registrar_only()
    async def setar(self, ctx, membro: discord.Member, campo: str, *, valor: str):
        """Define ou ajusta atributos, rolls (addroll) e consumíveis (setinv)."""
        command = ctx.invoked_with.lower()
        fields = {"setar": STATS, "addroll": tuple(INITIAL), "setinv": ITEMS}[command]
        if normalize(campo) == "all":
            if command == "setar":
                fields = main_stats(profile_roles(membro))
            elif command == "addroll":
                fields = BASIC_ROLLS
        else:
            fields = (field_name(campo, fields),)
        async with ctx.bot.db.admin(ctx.guild.id, ctx.author.id, ctx.invoked_with.lower()) as db:
            player = await db.player(membro.id)
            before = player.copy()
            changes = adjust(player, fields, valor)
            await db.save(membro.id, player)
        summary = "\n".join(f"**{f}** · {before[f]} → {value}" for f, value in changes.items())
        await report(ctx, f"Alteração • {command}", f"{membro.mention}\n{summary}")

    @commands.command(ignore_extra=False)
    @registrar_only()
    async def setvip(self, ctx, membro: discord.Member, vip: str, acao: str = "add"):
        """Concede ou remove um VIP e seus benefícios."""
        vip = normalize(vip)
        if vip == "tanjiro":
            vip = "tanjuro"
        if vip not in VIP_ROLES:
            raise GameError("Escolha Akaza, Tanjuro, Rui ou Murata.")
        remove = normalize(acao) in ("remove", "remover", "-")
        if not remove and normalize(acao) not in ("add", "adicionar", "+"):
            raise GameError("Use `add` ou `remove`.")
        async with role_session(ctx, membro, VIP_ROLES[vip], remove=remove, admin=True) as (
            db,
            roles,
        ):
            player = await db.player(membro.id)
            before = player.copy()
            apply_vip(player, vip, remove)
            await db.save(membro.id, player)
            if remove:
                roles.discard(VIP_ROLES[vip])
            else:
                roles.add(VIP_ROLES[vip])
            await db.sync_roles(membro.id, roles, update_vips=True)
            await db.audit(
                await db.character(membro.id), f"VIP {vip}", int(remove), int(not remove)
            )
        changes = "\n".join(f"{k} · {before[k]} → {v}" for k, v in player.items() if before[k] != v)
        action = "removido" if remove else "concedido"
        if in_test_mode(ctx.guild.id):
            action += " • simulação local"
        await report(ctx, f"VIP {vip.title()} {action}", f"{membro.mention}\n{changes}")

    @commands.command(aliases=["reset", "resetar-membro"], ignore_extra=False)
    @guild_permission("mention_everyone")
    async def resetar(self, ctx, membro: discord.Member):
        """Zera a ficha e reaplica os rolls iniciais e benefícios VIP."""
        async with ctx.bot.db.admin(ctx.guild.id, ctx.author.id, ctx.invoked_with.lower()) as db:
            player = await db.player(membro.id)
            reset_player(player, await db.with_test_vips(membro.id, role_ids(membro)))
            await db.save(membro.id, player)
            await db.sync_roles(membro.id, role_ids(membro))
            await db.end_panel("luta", membro.id)
            await db.clear_activities(membro.id)
            await db.audit(await db.character(membro.id), "ficha", None, "reiniciada")
        await report(
            ctx,
            "Ficha reiniciada",
            f"{membro.mention} recebeu os rolls iniciais e os bônus dos seus cargos VIP. O progresso das missões foi zerado. As habilidades e imagens foram preservadas.",
        )

    @commands.command(aliases=["resetar-tudo"], ignore_extra=False)
    @guild_owner()
    async def resetartudo(self, ctx, confirmacao: str = ""):
        """Reinicia os atributos, inventários e rolls do servidor."""
        sandbox = has_test_channel(ctx.guild.id)
        if confirmacao != str(ctx.guild.id):
            if sandbox:
                raise GameError(
                    f"Isso reinicia as fichas e encerra as atividades de todos neste teste. As fichas oficiais ficam intactas. Confirme com `!resetartudo {ctx.guild.id}`."
                )
            raise GameError(
                f"Isso zera atributos, itens, saldos de missões e níveis locais, encerra treinos e caças, restaura os seis rolls básicos e encerra as batalhas do servidor. Confirme com `!resetartudo {ctx.guild.id}`."
            )
        async with ctx.bot.db.admin(ctx.guild.id, ctx.author.id, ctx.invoked_with.lower()) as db:
            count = await db.reset_all()
        await report(
            ctx,
            "Teste reiniciado" if sandbox else "Servidor reiniciado",
            f"{count} fichas reiniciadas. Habilidades, imagens e rolls de Marca e Marechi preservados.",
        )

    @commands.command(ignore_extra=False)
    @registrar_only()
    async def setfamilia(self, ctx, membro: discord.Member, familia: str, acao: str = "add"):
        """Registra uma família confirmada pela equipe. Use remove para desvincular."""
        if normalize(acao) not in ("add", "remove", "remover"):
            raise GameError("Use add ou remove.")
        remove = normalize(acao) != "add"
        async with ctx.bot.db.admin(ctx.guild.id, ctx.author.id, "setfamilia") as db:
            name = await db.change_family(membro.id, familia, remove)
        await report(
            ctx,
            "Família removida" if remove else "Família registrada",
            f"{membro.mention} · {name}",
        )

    @commands.command(aliases=["histórico"], ignore_extra=False)
    @registrar_only()
    async def historico(self, ctx, membro: discord.Member, campo: str = "", pagina: int = 1):
        """Alterações administrativas recebidas pelo jogador, com filtro opcional."""
        if campo.isdecimal():
            pagina, campo = int(campo), ""
        field = field_name(campo, (*STATS, *INITIAL, *ITEMS)) if campo else None
        async with ctx.bot.db.session(ctx.guild.id) as db:
            entries = await db.history(user=membro.id, field=field, page=pagina)
        await ctx.send(embed=audit_page(entries, pagina))

    @commands.command(ignore_extra=False)
    @registrar_only()
    async def logs(self, ctx, registrador: discord.Member, pagina: int = 1):
        """Consulta as alterações feitas pelo registrador."""
        async with ctx.bot.db.session(ctx.guild.id) as db:
            entries = await db.history(actor=registrador.id, page=pagina)
        await ctx.send(embed=audit_page(entries, pagina))

    @commands.command(aliases=["transações"], ignore_extra=False)
    @registrar_only()
    async def transacoes(self, ctx, membro: discord.Member, pagina: int = 1):
        """Lista entradas e saídas do inventário."""
        async with ctx.bot.db.session(ctx.guild.id) as db:
            entries = await db.transactions(membro.id, pagina)
        await ctx.send(embed=transactions_page(entries, pagina))


async def setup(bot):
    await bot.add_cog(Administracao())
