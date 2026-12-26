import asyncio
import logging
import re
from weakref import WeakValueDictionary

import discord
from discord.ext import commands

from cogs.batalhas.combat import (
    FIGHT,
    add_fighter,
    battle_stats,
    known_abilities,
    number,
    start_fight,
    take_turn,
    update_pvp,
    verify_move,
)
from cogs.missoes.fluxo import begin, finish, verify_active
from game import GameError, normalize, snowflake
from maestrias import upgraded_moves
from utils import PANEL_DB_WAIT, embed, interaction_allowed, is_registrar, registrar_only, role_ids

from . import cenas, chat, midia
from .views import BUTTONS, FORMS, BattleButton, BattleView, PanelForm, fight_embed, pvp_embed

logger = logging.getLogger(__name__)


class Batalhas(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.locks = WeakValueDictionary()
        self.animations = midia.Animations()
        self.views = [BattleView(self, kind) for kind in BUTTONS]

    async def cog_load(self):
        self.bot.add_dynamic_items(BattleButton)
        for view in self.views:
            self.bot.add_view(view)

    async def cog_unload(self):
        self.bot.remove_dynamic_items(BattleButton)
        for view in self.views:
            view.stop()

    def lock(self, kind, guild, owner):
        return self.locks.setdefault((kind, guild, owner), asyncio.Lock())

    @staticmethod
    async def load_panel(db, kind, owner, message):
        state = await db.panel(kind, owner, message)
        if kind == "luta" and "quest" not in state and state.get("enemy") not in FIGHT["enemies"]:
            raise GameError("Missão incompatível. Encerre com `!luta reset`.")
        return state

    @commands.command(ignore_extra=False)
    async def luta(self, ctx, inimigo: str = "oni1"):
        """Inicia uma missão. Use retomar ou reset para uma luta aberta."""
        await self.open_panel(ctx, "luta", ctx.author.id, normalize(inimigo))

    @commands.command(ignore_extra=False)
    @registrar_only()
    async def pvp(self, ctx, turnos: str = "0"):
        """Abre o painel de combate dos registradores neste canal."""
        await self.open_panel(ctx, "pvp", ctx.channel.id, normalize(turnos))

    async def start_mission(self, member, channel, key, *, ctx=None, interaction=None):
        guild = member.guild.id
        owner = member.id
        async with self.lock("luta", guild, owner):
            previous = interaction.message.id if interaction else ctx.message.id
            async with self.bot.db.session(
                guild, actor=owner, command="missao", wait_timeout=PANEL_DB_WAIT
            ) as db:
                state = await begin(db, member, channel, key)
                state["revision"] = 0
                await db.save_panel("luta", owner, previous, state)
            try:
                if chat.enabled(guild, channel.id):
                    text = chat.turn_text(state, member)
                    if interaction:
                        await interaction.response.edit_message(content=text, embed=None, view=None)
                        return
                    message = await chat.reply(ctx, text)
                else:
                    view = BattleView(self, "luta", state)
                    result = fight_embed(state, member)
                    if interaction:
                        await interaction.response.edit_message(embed=result, view=view)
                        return
                    message = await ctx.send(embed=result, view=view)
            except BaseException:
                async with self.bot.db.session(guild) as db:
                    await db.end_panel("luta", owner, message=previous)
                raise
            async with self.bot.db.session(guild) as db:
                if not await db.replace_panel_message("luta", owner, previous, 0, message.id):
                    raise GameError("A missão foi encerrada durante o envio.")

    async def open_panel(self, ctx, kind, owner, arg):
        async with self.lock(kind, ctx.guild.id, owner):
            if arg == "reset":
                response = "Batalha encerrada."
                async with self.bot.db.session(
                    ctx.guild.id, actor=ctx.author.id, command="abandonar"
                ) as db:
                    state = await db.panel(kind, owner)
                    if state and "quest" in state:
                        await finish(db, owner, state, abandon=True)
                        response += " " + state["log"]
                    await db.end_panel(kind, owner)
                await ctx.send(response)
                return
            async with self.bot.db.session(ctx.guild.id) as db:
                previous = await db.panel_message(kind, owner)
                if arg == "retomar":
                    if previous is None:
                        raise GameError("Não há batalha em andamento.")
                    state = await self.load_panel(db, kind, owner, previous)
                    if "quest" in state:
                        verify_active(db, state["quest"], ctx.author, ctx.channel.id)
                elif previous is not None:
                    raise GameError(
                        f"Já há uma batalha aberta. Use `!{kind} retomar` ou `!{kind} reset`."
                    )
                else:
                    if kind == "luta":
                        if await db.training(owner) or await db.hunting(owner):
                            raise GameError("Conclua o treino ou a caça antes de abrir outra luta.")
                        state = start_fight(
                            await db.player(owner), role_ids(ctx.author), arg, guild_id=ctx.guild.id
                        )
                    else:
                        state = {"fighters": {}, "turn": 1, "limit": number(arg), "end": False}
                    # Reserva a batalha antes do envio sem bloquear o SQLite durante a chamada.
                    state["revision"] = 0
                    previous = ctx.message.id
                    await db.save_panel(kind, owner, previous, state)
            by_chat = kind == "luta" and chat.enabled(ctx.guild.id, ctx.channel.id)
            try:
                if by_chat:
                    message = await chat.reply(ctx, chat.turn_text(state, ctx.author))
                else:
                    result = fight_embed(state, ctx.author) if kind == "luta" else pvp_embed(state)
                    message = await ctx.send(embed=result, view=BattleView(self, kind, state))
            except BaseException:
                if arg != "retomar":
                    async with self.bot.db.session(ctx.guild.id) as db:
                        await db.end_panel(kind, owner, message=previous)
                raise
            async with self.bot.db.session(ctx.guild.id) as db:
                linked = await db.replace_panel_message(
                    kind, owner, previous, state["revision"], message.id
                )
            if not linked and not by_chat:
                try:
                    await message.edit(view=None)
                except discord.HTTPException:
                    logger.warning("Não consegui remover os botões do painel %s", message.id)
            if not linked:
                raise GameError("A batalha foi encerrada ou alterada durante o envio.")

    @staticmethod
    async def move_data(db, owner, roles):
        await db.sync_equipment(owner, roles)
        roles = await db.learned_roles(owner, roles)
        moves = upgraded_moves(await db.moves(), await db.masteries(owner), roles, db.id)
        return roles, moves

    @staticmethod
    async def save_turn(db, kind, owner, message, state, *, scene=""):
        if state["end"] and "quest" in state:
            await finish(db, owner, state)
        if scene:
            state["log"] = f"{scene}\n{state['log']}"
        state["revision"] += 1
        if state["end"]:
            await db.end_panel(kind, owner)
        else:
            await db.save_panel(kind, owner, message, state)

    @commands.command(name="golpes", aliases=list(chat.BASIC))
    async def chat_action(self, ctx, *, filtro: str = ""):
        """Consulta os golpes disponíveis ou joga uma rodada pelo chat."""
        if not chat.enabled(ctx.guild.id, ctx.channel.id):
            raise GameError("Neste servidor, use os controles do painel de luta.")
        key = normalize(ctx.invoked_with)
        if filtro and key != "golpes":
            raise GameError(f"Use `{ctx.prefix}{key}` sem argumentos.")
        if not await self.chat_turn(ctx, key, filtro):
            raise GameError("Você não está em combate. Abra `.missao` ou use `!luta`.")

    async def play_technique(self, ctx, key):
        if key not in chat.COMBAT_TECHNIQUES and key not in chat.ACTIONS:
            return False
        return await self.chat_turn(ctx, key)

    async def chat_turn(self, ctx, key, query=""):
        """Retorna False se um comando de RPG deve seguir o fluxo normal."""
        guild, owner = ctx.guild.id, ctx.author.id
        if not chat.enabled(guild, ctx.channel.id):
            return False
        lock = self.lock("luta", guild, owner)
        if lock.locked():
            raise GameError("Aguarde a resposta do turno anterior.")
        async with lock:
            async with self.bot.db.session(guild, actor=owner, command="luta") as db:
                previous = await db.panel_message("luta", owner)
                if previous is None:
                    return False
                # A última mensagem publicada delimita o turno, inclusive após um reinício.
                if ctx.message.id <= previous:
                    raise GameError("Essa rodada já passou. Confira `!missao retomar`.")
                state = await self.load_panel(db, "luta", owner, previous)
                if "quest" in state and key != "fugir":
                    verify_active(db, state["quest"], ctx.author, ctx.channel.id)
                roles = role_ids(ctx.author)
                gif = None
                if key == "golpes":
                    roles, moves = await self.move_data(db, owner, roles)
                    text = chat.move_list(state, ctx.author, roles, moves, query)
                else:
                    action = chat.action_for(state, key)
                    moves = {}
                    if action == "tecnica":
                        roles, moves = await self.move_data(db, owner, roles)
                    hp = state["hp"]
                    take_turn(
                        state,
                        action,
                        owner,
                        roles,
                        key if action == "tecnica" else None,
                        moves=moves,
                        guild_id=guild,
                    )
                    scene, gif = cenas.scene(
                        state,
                        action,
                        key,
                        ctx.author,
                        took_damage=state["hp"] < hp,
                        prefix=ctx.prefix,
                        move=moves.get(key),
                    )
                    # Grava a jogada e os prêmios antes de enviar a resposta.
                    await self.save_turn(db, "luta", owner, ctx.message.id, state, scene=scene)
                    text = chat.turn_text(state, ctx.author)
            file = None
            if gif and ctx.bot_permissions.attach_files:
                file = await self.animations.attachment(gif)
            message = await chat.reply(ctx, text, file=file)
            if key != "golpes" and not state["end"]:
                async with self.bot.db.session(guild) as db:
                    linked = await db.replace_panel_message(
                        "luta", owner, ctx.message.id, state["revision"], message.id
                    )
                if not linked:
                    raise GameError("A batalha foi encerrada ou alterada durante o envio.")
            return True

    async def handle(self, interaction, kind, action, values=None, revision=None):
        # Os botões dinâmicos também chegam aqui sem passar pela BattleView.
        if not interaction_allowed(interaction):
            return
        guild = interaction.guild_id
        member = interaction.user
        if kind == "luta" and chat.enabled(guild, interaction.channel_id):
            raise GameError("A luta agora é pelo chat. Use `!missao retomar` para ver seu turno.")
        if kind == "pvp" and not is_registrar(member):
            raise GameError("Você não pode usar este painel.")
        if not interaction.message or action not in {b[0] for b in BUTTONS[kind]}:
            raise GameError("Este painel não está mais disponível.")
        owner = member.id if kind == "luta" else interaction.channel_id
        message = interaction.message.id
        lock = self.lock(kind, guild, owner)
        if lock.locked():
            raise GameError("O painel está sendo atualizado. Aguarde a próxima ação.")
        async with lock:
            async with self.bot.db.session(
                guild, actor=member.id, command=kind, wait_timeout=PANEL_DB_WAIT
            ) as db:
                state = await self.load_panel(db, kind, owner, message)
                if revision is not None and state["revision"] != revision:
                    raise GameError(
                        f"O painel mudou. Use os botões atualizados ou `!{kind} retomar`."
                    )
                if "quest" in state and action != "fugir":
                    verify_active(db, state["quest"], member, interaction.channel_id)
                roles = role_ids(member)
                moves = {}
                if kind == "luta" and (
                    action == "habilidades" or (action == "tecnica" and values is not None)
                ):
                    roles, moves = await self.move_data(db, owner, roles)
                if values is None and action in FORMS:
                    form = PanelForm(self, kind, action, state["revision"])
                elif action == "habilidades":
                    await db.sync_skill_group(owner, roles)
                    details = self.details(state, member, await db.skills(owner), moves, roles)
                else:
                    if kind == "luta":
                        move = values["move"] if values else None
                        take_turn(
                            state,
                            action,
                            owner,
                            roles,
                            move,
                            moves=moves,
                            guild_id=guild,
                        )
                    elif action == "adicionar":
                        await self.add_member(db, state, values)
                    else:
                        update_pvp(state, action, values)
                    await self.save_turn(db, kind, owner, message, state)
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
        if name.startswith("<@") or (name.isdecimal() and len(name) >= 15):
            match = re.fullmatch(r"<@!?(\d+)>", name)
            uid = snowflake(match[1] if match else name)
            name = f"<@{uid}>"
            maximum = maximum or str(battle_stats(await db.player(uid), db.id)["Vida"])
        else:
            name = discord.utils.escape_markdown(name, as_needed=True)
        add_fighter(state, name, maximum, values["hp"])

    @staticmethod
    def details(state, member, skills, moveset, roles):
        moves = []
        for name in moveset:
            try:
                verify_move(state, name, member.id, roles, moveset, guild_id=member.guild.id)
            except GameError:
                continue
            moves.append(f"`{name}`")
        abilities = known_abilities(roles, skills, guild_id=member.guild.id)
        text = "**Técnicas disponíveis agora**\n" + (" · ".join(moves) or "Nenhuma.")
        text += "\n\n**Habilidades da ficha e dos cargos**\n" + (
            " · ".join(f"`-{key}`" for key in abilities) or "Nenhuma."
        )
        text += "\n\nUse **Técnica** para aplicar um golpe. Os comandos de habilidade são para o RPG manual."
        return embed("🔮 Ações de combate", text)


async def setup(bot):
    await bot.add_cog(Batalhas(bot))
