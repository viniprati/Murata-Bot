import re

import discord
from discord.ext import commands

import config
from database.repositories.habilidades import QUOTAS, SUPERIOR_ONE
from game import SKILLS, GameError, normalize, skill_id
from utils import embed, guild_owner, guild_permission, registrar_only, report, role_ids

from .views import ResetSkills


async def refresh_groups(db, guild):
    ids = set(await db.grouped_users())
    if hasattr(guild, "get_role") and (role := guild.get_role(SUPERIOR_ONE)):
        ids.update(member.id for member in role.members if not member.bot)
    for uid in ids:
        if member := guild.get_member(uid):
            await db.sync_skill_group(uid, role_ids(member))


class Habilidades(commands.Cog):
    @commands.command(aliases=["resetarhabilidades", "resetarhab"], ignore_extra=False)
    @registrar_only()
    async def resethab(self, ctx, membro: discord.Member, grupo: str = "todas"):
        """Remove as habilidades registradas de um membro após confirmação."""
        scope = normalize(grupo)
        async with ctx.bot.db.session(ctx.guild.id) as db:
            snapshot = await db.skill_snapshot(membro.id, scope)
        if not snapshot[1]:
            raise GameError("Não há habilidades registradas nessa seleção.")
        names = "\n".join(f"• {SKILLS[i]['name']}" for i in snapshot[1])
        await ctx.send(
            embed=embed(
                "Confirmar remoção de habilidades",
                f"{membro.mention} · {scope}\n{names}\n\nOs benefícios de cargos e as maestrias serão mantidos.",
            ),
            view=ResetSkills(ctx, membro, scope, snapshot),
        )

    @commands.command()
    async def hablist(self, ctx):
        """Lista IDs e vagas de todas as habilidades."""
        async with ctx.bot.db.session(ctx.guild.id) as db:
            await refresh_groups(db, ctx.guild)
            counts = await db.counts()
        lines = []
        for i, skill in SKILLS.items():
            used, maximum = counts[i]
            extra = " • extra" if skill["extra"] else ""
            if i in QUOTAS:
                a, b = QUOTAS[i]
                extra += (
                    f" · humanos {a}, onis {b}" if i in (8, 25) else f" · comuns {a}, quebra {b}"
                )
            lines.append(
                f"`{i:02d}` {skill['emoji']} {skill['name']} • {skill['group']}{extra} · **{used}/{maximum if maximum is not None else '∞'}**"
            )
        await ctx.send(embed=embed("📚 Habilidades • uso por servidor", "\n".join(lines)))

    @commands.command(usage="[remove] @membro ID ou nome")
    @registrar_only()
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
            if not remove and (skill in QUOTAS or skill in (11, 14)):
                await refresh_groups(db, ctx.guild)
            roles = role_ids(member)
            if ctx.guild.id == config.TEST_GUILD_ID and roles.isdisjoint(config.CLASSES):
                roles.add(config.ONI if SKILLS[skill]["group"] == "Oni" else config.HUMAN)
            used, maximum = await db.change_skill(member.id, skill, remove, roles=roles)
        action = "removida" if remove else "adicionada"
        await report(
            ctx,
            f"Habilidade {action}",
            f"{member.mention} • #{skill} **{SKILLS[skill]['name']}**\nUso no servidor · {used}/{maximum if maximum is not None else '∞'}",
        )

    @commands.command(ignore_extra=False)
    @guild_permission("manage_messages")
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
    @registrar_only()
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
    @registrar_only()
    async def registrarhab(self, ctx, membro: discord.Member):
        """Confere o registro automático de um membro."""
        async with ctx.bot.db.session(ctx.guild.id) as db:
            await db.sync_skill_group(membro.id, role_ids(membro))
            ids = await db.skills(membro.id)
        summary = ", ".join(SKILLS[i]["name"] for i in ids) or "Nenhuma habilidade."
        await ctx.send(
            embed=embed("Registro automático de habilidades", f"{membro.mention} • {summary}")
        )


async def setup(bot):
    await bot.add_cog(Habilidades())
