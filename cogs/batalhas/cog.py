import asyncio
import re
from weakref import WeakValueDictionary

import discord
from discord.ext import commands

from cogs.batalhas.combat import (
    add_fighter,
    known_abilities,
    number,
    start_fight,
    take_turn,
    update_pvp,
    verify_move,
)
from game import GameError, normalize
from utils import allowed, embed, is_registrar, registrar_only, role_ids

from .views import BUTTONS, FORMS, BattleView, PanelForm, fight_embed, pvp_embed


class Batalhas(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.locks = WeakValueDictionary()
        self.views = [BattleView(self, kind) for kind in BUTTONS]

    async def cog_load(self):
        for view in self.views:
            self.bot.add_view(view)

    async def cog_unload(self):
        for view in self.views:
            view.stop()

    def lock(self, kind, guild, owner):
        return self.locks.setdefault((kind, guild, owner), asyncio.Lock())

    @commands.command(ignore_extra=False)
    async def luta(self, ctx, inimigo: str = "oni1"):
        """Inicia uma missão. Use retomar ou reset para uma luta aberta."""
        await self.open_panel(ctx, "luta", ctx.author.id, normalize(inimigo))

    @commands.command(ignore_extra=False)
    @registrar_only()
    async def pvp(self, ctx, turnos: str = "0"):
        """Abre o painel de combate dos registradores neste canal."""
        await self.open_panel(ctx, "pvp", ctx.channel.id, normalize(turnos))

    async def open_panel(self, ctx, kind, owner, arg):
        async with self.lock(kind, ctx.guild.id, owner):
            async with self.bot.db.session(ctx.guild.id) as db:
                current = await db.panel(kind, owner)
                if arg == "reset":
                    await db.end_panel(kind, owner)
                    state = None
                elif arg == "retomar":
                    if not current:
                        raise GameError("Não há batalha em andamento.")
                    state = current
                elif current:
                    raise GameError(
                        f"Já há uma batalha aberta. Use `!{kind} retomar` ou `!{kind} reset`."
                    )
                elif kind == "luta":
                    state = start_fight(await db.player(owner), role_ids(ctx.author), arg)
                else:
                    state = {"fighters": {}, "turn": 1, "limit": number(arg), "end": False}
            if state is None:
                await ctx.send("Batalha encerrada.")
                return
            state.setdefault("revision", 0)
            result = fight_embed(state, ctx.author) if kind == "luta" else pvp_embed(state)
            message = await ctx.send(embed=result, view=BattleView(self, kind, state))
            async with self.bot.db.session(ctx.guild.id) as db:
                await db.save_panel(kind, owner, message.id, state)

    async def handle(self, interaction, kind, action, values=None, revision=None):
        guild = interaction.guild_id
        member = interaction.user
        if not allowed(guild) or (kind == "pvp" and not is_registrar(member)):
            raise GameError("Você não pode usar este painel.")
        owner = member.id if kind == "luta" else interaction.channel_id
        message = interaction.message.id
        async with self.lock(kind, guild, owner):
            async with self.bot.db.session(guild) as db:
                state = await db.panel(kind, owner, message)
                if revision is not None and state["revision"] != revision:
                    raise GameError("O painel mudou. Abra o formulário novamente.")
                if values is None and action in FORMS:
                    form = PanelForm(self, kind, action, state["revision"])
                elif action == "habilidades":
                    details = self.details(state, member, await db.skills(owner), await db.moves())
                else:
                    if kind == "luta":
                        move = normalize(values["move"]).lstrip("-!") if values else None
                        take_turn(
                            state,
                            action,
                            owner,
                            role_ids(member),
                            move,
                            moves=await db.moves() if action == "tecnica" else {},
                            guild_id=guild,
                        )
                    elif action == "adicionar":
                        await self.add_member(db, state, values)
                    else:
                        update_pvp(state, action, values)
                    state["revision"] += 1
                    if state["end"]:
                        await db.end_panel(kind, owner)
                    else:
                        await db.save_panel(kind, owner, message, state)
            if values is None and action in FORMS:
                await interaction.response.send_modal(form)
            elif action == "habilidades":
                await interaction.response.send_message(embed=details, ephemeral=True)
            else:
                view = None if state["end"] else BattleView(self, kind, state)
                result = fight_embed(state, member) if kind == "luta" else pvp_embed(state)
                await interaction.response.edit_message(embed=result, view=view)

    @staticmethod
    async def add_member(db, state, values):
        name = values["name"]
        maximum = values["maximum"]
        match = re.fullmatch(r"<@!?(\d{17,19})>|(\d{17,19})", name)
        if match:
            uid = int(match[1] or match[2])
            if uid >= 2**63:
                raise GameError("ID inválido.")
            name = f"<@{uid}>"
            maximum = maximum or str((await db.player(uid))["Vida"])
        else:
            name = discord.utils.escape_markdown(name, as_needed=True)
        add_fighter(state, name, maximum, values["hp"])

    @staticmethod
    def details(state, member, skills, moveset):
        roles = role_ids(member)
        moves = []
        for name in moveset:
            try:
                verify_move(state, name, member.id, roles, moveset, guild_id=member.guild.id)
            except GameError:
                continue
            moves.append(f"`{name}`")
        abilities = known_abilities(roles, skills)
        text = "**Técnicas disponíveis agora**\n" + (" · ".join(moves) or "Nenhuma.")
        text += "\n\n**Habilidades da ficha e dos cargos**\n" + (
            " · ".join(f"`-{key}`" for key in abilities) or "Nenhuma."
        )
        text += "\n\nUse **Técnica** para aplicar um golpe. Os comandos de habilidade são para o RPG manual."
        return embed("🔮 Ações de combate", text)


async def setup(bot):
    await bot.add_cog(Batalhas(bot))
