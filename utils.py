import asyncio
import logging
from contextlib import asynccontextmanager

import discord
from discord.ext import commands

import config
from game import GameError

logger = logging.getLogger(__name__)
ROLE_UPDATE_TIMEOUT = 10
# Reserva tempo para o Discord receber a resposta antes de expirar a interação.
PANEL_DB_WAIT = 1.5


def allowed(guild_id):
    return guild_id is not None and (
        not config.ALLOWED_GUILD_IDS or guild_id in config.ALLOWED_GUILD_IDS
    )


def channel_allowed(guild_id, channel_id):
    exclusive = config.EXCLUSIVE_CHANNELS.get(guild_id)
    return allowed(guild_id) and (exclusive is None or channel_id == exclusive)


def message_allowed(message):
    return message.guild is not None and channel_allowed(message.guild.id, message.channel.id)


def interaction_allowed(interaction):
    return channel_allowed(interaction.guild_id, interaction.channel_id)


def role_ids(member):
    return {r.id for r in member.roles}


def profile_roles(member):
    """Usa os atributos de humano no teste sem exigir um cargo de classe."""
    roles = role_ids(member)
    if config.has_test_channel(member.guild.id) and roles.isdisjoint(
        (config.HUMAN, config.HYBRID, config.ONI)
    ):
        roles.add(config.ONI if config.MUZAN in roles else config.HUMAN)
    elif config.in_test_mode(member.guild.id) and roles.isdisjoint(config.CLASSES):
        roles.add(config.HUMAN)
    return roles


def has_guild_permission(member, permission):
    return config.in_test_mode(member.guild.id) or getattr(member.guild_permissions, permission)


def guild_permission(permission):
    async def predicate(ctx):
        if ctx.guild is None:
            raise commands.NoPrivateMessage()
        if not has_guild_permission(ctx.author, permission):
            raise commands.MissingPermissions([permission])
        return True

    return commands.check(predicate)


def is_registrar(member):
    """Considera apenas os cargos do membro no servidor em que ele está interagindo."""
    if has_guild_permission(member, "manage_nicknames"):
        return True
    return config.TEST_REGISTRAR_ROLE_ID in role_ids(member)


def registrar_only():
    async def predicate(ctx):
        if ctx.guild is None:
            raise commands.NoPrivateMessage()
        if not is_registrar(ctx.author):
            raise commands.MissingPermissions(["manage_nicknames"])
        return True

    return commands.check(predicate)


def embed(title, description="", color=config.COLOR):
    return discord.Embed(title=title, description=description, color=color).set_footer(
        text="🌙 Night Vision • Murata"
    )


def require_embed(ctx):
    permissions = ctx.bot_permissions
    can_send = (
        permissions.send_messages_in_threads
        if isinstance(ctx.channel, discord.Thread)
        else permissions.send_messages
    )
    if not can_send or not permissions.embed_links:
        raise GameError(
            "Preciso de **Enviar mensagens** e **Incorporar links** neste canal. "
            "Nenhuma alteração foi feita."
        )


def card(data, member):
    color = int(data.get("color", "204c81").lstrip("#"), 16)
    result = embed(data["title"], data["description"].replace("{autor}", member.mention), color)
    if data.get("image"):
        result.set_image(url=data["image"])
    if data.get("footer"):
        result.set_footer(text=data["footer"], icon_url=member.display_avatar.url)
    return result


def guild_owner():
    async def predicate(ctx):
        return ctx.guild is not None and (
            config.in_test_mode(ctx.guild.id) or ctx.author.id == ctx.guild.owner_id
        )

    return commands.check(predicate)


async def report(ctx, title, message):
    result = embed(title, message)
    if config.has_test_channel(ctx.guild.id):
        result.set_footer(text="🧪 Canal de teste • alterações só nas fichas de teste")
    result.add_field(name="Responsável", value=ctx.author.mention)
    result.add_field(name="Canal", value=ctx.channel.mention)
    channel = ctx.guild.get_channel(config.LOG_CHANNEL_ID)
    if channel and channel != ctx.channel and channel_allowed(ctx.guild.id, channel.id):
        try:
            await channel.send(embed=result)
        except discord.HTTPException:
            logger.exception("Falha ao publicar log no servidor %s", ctx.guild.id)
            result.set_footer(
                text="Alteração salva. Falha ao enviar o registro para o canal de logs."
            )
    await ctx.send(embed=result)


@asynccontextmanager
async def role_session(ctx, member, role_id, *, remove=False, admin=False):
    """Consulta o Discord antes da transação e confirma o saldo só após mudar o cargo."""
    if config.in_test_mode(ctx.guild.id):
        async with ctx.bot.db.session(
            ctx.guild.id, actor=ctx.author.id, command=ctx.invoked_with.lower(), admin=admin
        ) as db:
            roles = await db.with_test_vips(member.id, role_ids(member))
            if (role_id in roles) != remove:
                raise GameError(
                    "O membro não tem esse cargo de teste."
                    if remove
                    else "O membro já tem esse cargo de teste."
                )
            yield db, roles
        return
    role = ctx.guild.get_role(role_id)
    if role is None or not role.is_assignable():
        raise GameError(
            "Cargo indisponível. Verifique o ID, a hierarquia e a permissão de gerenciar cargos."
        )
    # O cache do Discord pode ainda não refletir o último comando do mesmo membro.
    key = (ctx.guild.id, member.id)
    async with ctx.bot.role_locks.setdefault(key, asyncio.Lock()):
        member = await ctx.guild.fetch_member(member.id)
        roles = role_ids(member)
        if (role_id in roles) != remove:
            raise GameError(
                "O membro não tem esse cargo." if remove else "O membro já tem esse cargo."
            )
        async with ctx.bot.db.session(
            ctx.guild.id, actor=ctx.author.id, command=ctx.invoked_with.lower(), admin=admin
        ) as db:
            yield db, roles
            change = member.remove_roles if remove else member.add_roles
            try:
                # A alteração precisa terminar antes do commit. Limita a espera com o banco preso.
                async with asyncio.timeout(ROLE_UPDATE_TIMEOUT):
                    await change(role, reason=f"Murata • {ctx.command} • {ctx.author.id}")
            except TimeoutError as error:
                raise GameError(
                    "O Discord não confirmou a troca de cargo a tempo. "
                    "O saldo foi mantido. Confira o cargo antes de repetir."
                ) from error


async def interaction_error(interaction, error):
    text = str(error) if isinstance(error, GameError) else "Não consegui atualizar o painel."
    if not isinstance(error, GameError):
        logger.error("Falha na interação", exc_info=error)
    try:
        if interaction.response.is_done():
            await interaction.followup.send(text, ephemeral=True)
        else:
            await interaction.response.send_message(text, ephemeral=True)
    except discord.HTTPException:
        logger.warning("Não consegui responder à interação %s", interaction.id)


class GameModal(discord.ui.Modal):
    async def interaction_check(self, interaction):
        return interaction_allowed(interaction)

    async def on_error(self, interaction, error):
        await interaction_error(interaction, error)


class GameView(discord.ui.View):
    async def interaction_check(self, interaction):
        return interaction_allowed(interaction)

    async def on_error(self, interaction, error, item):
        await interaction_error(interaction, error)


class OwnerView(GameView):
    def __init__(self, owner, timeout=300):
        super().__init__(timeout=timeout)
        self.owner = owner

    async def interaction_check(self, interaction):
        if not await super().interaction_check(interaction):
            return False
        if interaction.user.id != self.owner:
            await interaction.response.send_message(
                "Abra seu próprio painel para usar os botões.", ephemeral=True
            )
            return False
        return True
