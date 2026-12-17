import re

import discord
from discord.ext import commands

from game import SKILLS, GameError, normalize, skill_id
from utils import embed, guild_owner, report


class Habilidades(commands.Cog):
    @commands.command()
    async def hablist(self, ctx):
        """Lista IDs e vagas de todas as habilidades."""
        async with ctx.bot.db.session(ctx.guild.id) as db:
            counts = await db.counts()
        lines = []
        for i, skill in SKILLS.items():
            used, maximum = counts[i]
            extra = " • extra" if skill["extra"] else ""
            lines.append(
                f"`{i:02d}` {skill['emoji']} {skill['name']} • {skill['group']}{extra} · **{used}/{maximum}**"
            )
        await ctx.send(embed=embed("📚 Habilidades • uso por servidor", "\n".join(lines)))

    @commands.command(usage="[remove] @membro ID ou nome")
    @commands.has_guild_permissions(manage_nicknames=True)
    async def sethab(self, ctx, *, busca: str):
        """Atribui ou remove uma habilidade pelo ID, nome ou apelido."""
        targets = re.findall(r"<@!?\d+>|(?<!\S)\d{17,20}(?!\S)", busca)
        if len(targets) != 1:
            raise GameError("Informe um membro e uma habilidade. Exemplo — `!sethab @membro 6`.")
        member = await commands.MemberConverter().convert(ctx, targets[0])
        text = busca.replace(targets[0], " ").strip()
        remove = normalize(text).split()[:1] in (["remove"], ["remover"], ["-"])
        if remove:
            text = text.partition(" ")[2]
        skill = skill_id(text)
        async with ctx.bot.db.admin(ctx.guild.id, ctx.author.id, ctx.invoked_with.lower()) as db:
            used, maximum = await db.change_skill(member.id, skill, remove)
        action = "removida" if remove else "adicionada"
        await report(
            ctx,
            f"Habilidade {action}",
            f"{member.mention} • #{skill} **{SKILLS[skill]['name']}**\nUso no servidor · {used}/{maximum}",
        )

    @commands.command(ignore_extra=False)
    @commands.has_guild_permissions(manage_messages=True)
    async def sethabmax(self, ctx, habilidade: int, maximo: int):
        """Ajusta o número de vagas de uma habilidade."""
        async with ctx.bot.db.admin(ctx.guild.id, ctx.author.id, ctx.invoked_with.lower()) as db:
            await db.set_limit(habilidade, maximo)
        await report(ctx, "Limite atualizado", f"{SKILLS[habilidade]['name']} • {maximo} vagas.")

    @commands.command(ignore_extra=False)
    @guild_owner()
    async def habsetup(self, ctx, confirmacao: str = ""):
        """Restaura os limites originais sem apagar habilidades."""
        if normalize(confirmacao) != "force":
            raise GameError(
                "Para restaurar os limites de todas as habilidades, use `!habsetup force`."
            )
        async with ctx.bot.db.admin(ctx.guild.id, ctx.author.id, ctx.invoked_with.lower()) as db:
            await db.reset_limits()
        await report(ctx, "Limites restaurados", "As habilidades dos membros foram preservadas.")

    @commands.command(aliases=["habmigrate", "migrarhab"])
    @commands.has_guild_permissions(manage_nicknames=True)
    async def habusuarios(self, ctx, pagina: int = 1):
        """Lista os membros com habilidades. O registro é automático."""
        async with ctx.bot.db.session(ctx.guild.id) as db:
            entries = await db.skill_owners(pagina)
        lines = [f"<@{uid}> • `{ids}`" for uid, ids in entries]
        await ctx.send(
            embed=embed(
                f"Registro automático de habilidades • {pagina}",
                "\n".join(lines) or "Nenhum registro nesta página.",
            )
        )

    @commands.command()
    @commands.has_guild_permissions(manage_nicknames=True)
    async def registrarhab(self, ctx, membro: discord.Member):
        """Confere o registro automático de um membro."""
        async with ctx.bot.db.session(ctx.guild.id) as db:
            ids = await db.skills(membro.id)
        summary = ", ".join(SKILLS[i]["name"] for i in ids) or "Nenhuma habilidade."
        await ctx.send(
            embed=embed("Registro automático de habilidades", f"{membro.mention} • {summary}")
        )


async def setup(bot):
    await bot.add_cog(Habilidades())
