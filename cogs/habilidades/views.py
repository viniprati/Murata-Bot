from typing import ClassVar

import discord

from cogs._catalogo import CatalogView
from database.repositories.habilidades import QUOTAS, RACE_QUOTAS, SUPERIOR_ONE
from game import SKILLS, GameError, normalize
from utils import PANEL_DB_WAIT, OwnerView, embed, is_registrar, role_ids


async def refresh_groups(db, guild):
    ids = set(await db.grouped_users())
    if hasattr(guild, "get_role") and (role := guild.get_role(SUPERIOR_ONE)):
        ids.update(member.id for member in role.members if not member.bot)
    for uid in ids:
        if member := guild.get_member(uid):
            await db.sync_skill_group(uid, role_ids(member))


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


def skill_line(skill_id, counts, quotas):
    skill = SKILLS[skill_id]
    used, maximum = counts[skill_id]
    remaining = maximum - used if maximum is not None else None
    detail = ""
    if skill_id in QUOTAS:
        limits = QUOTAS[skill_id]
        groups = quotas[skill_id]
        names = ("Humanos", "Onis") if skill_id in RACE_QUOTAS else ("Oni comum", "Quebra")
        group_space = sum(max(0, limit - n) for n, limit in zip(groups, limits, strict=True))
        remaining = group_space if remaining is None else min(remaining, group_space)
        parts = [
            f"{label} **{n}/{limit}**"
            for label, n, limit in zip(names, groups, limits, strict=True)
        ]
        if used > sum(groups):
            parts.append(f"Sem grupo **{used - sum(groups)}**")
        detail = "\n　" + " · ".join(parts)
    if remaining is None:
        status = "♾️"
    elif remaining <= 0:
        status = "🔴"
    elif remaining == 1:
        status = "🟡"
    else:
        status = "🟢"
    total = f"{used}/{maximum if maximum is not None else '∞'}"
    return f"{status} `{skill_id:02d}` {skill['emoji']} **{skill['name']}** · {total}{detail}"


class SkillCatalog(CatalogView):
    tabs: ClassVar = {"humano": "🧑 Humano", "oni": "👹 Oni", "neutra": "🌐 Neutra"}

    async def page(self, key, *, wait_timeout):
        if key is None:
            lines = []
            for category, title in self.tabs.items():
                total = sum(normalize(s["group"]) == category for s in SKILLS.values())
                lines.append(f"{title} · **{total}** habilidades")
            return embed(
                "📚 Central de Habilidades",
                "Escolha uma categoria para consultar os IDs e as vagas.\n\n"
                + "\n".join(lines)
                + f"\n\nAcesso direto com `{self.prefix}hablist oni`.",
            )
        async with self.db.session(self.guild.id, wait_timeout=wait_timeout) as db:
            await refresh_groups(db, self.guild)
            counts = await db.counts()
            quotas = await db.quota_usage()
        lines = ["🟢 Disponível  ·  🟡 Última vaga  ·  🔴 Lotada  ·  ♾️ Sem limite"]
        for extra, title in ((False, "Comuns"), (True, "Extras")):
            entries = [
                skill_line(i, counts, quotas)
                for i, s in SKILLS.items()
                if normalize(s["group"]) == key and s["extra"] == extra
            ]
            if entries:
                lines.append(f"\n**{title} · {len(entries)}**")
                lines.extend(entries)
        result = embed(f"{self.tabs[key]} • Habilidades", "\n".join(lines))
        result.set_footer(text="Vagas ocupadas / limite • Clique na categoria para atualizar")
        return result
