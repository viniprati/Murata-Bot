import logging

import discord
from discord.ext import commands

import config
from game import GameError

logger = logging.getLogger(__name__)


def allowed(guild_id):
    return guild_id is not None and (
        not config.ALLOWED_GUILD_IDS or guild_id in config.ALLOWED_GUILD_IDS
    )


def role_ids(member):
    return {r.id for r in member.roles}


def profile_roles(member):
    """Usa os atributos de humano no teste sem exigir um cargo de classe da Night Vision."""
    roles = role_ids(member)
    if member.guild.id == config.TEST_GUILD_ID and roles.isdisjoint(config.CLASSES):
        roles.add(config.HUMAN)
    return roles


def has_guild_permission(member, permission):
    return member.guild.id == config.TEST_GUILD_ID or getattr(member.guild_permissions, permission)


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
            ctx.guild.id == config.TEST_GUILD_ID or ctx.author.id == ctx.guild.owner_id
        )

    return commands.check(predicate)


async def report(ctx, title, message):
    result = embed(title, message)
    result.add_field(name="Responsável", value=ctx.author.mention)
    result.add_field(name="Canal", value=ctx.channel.mention)
    channel = ctx.guild.get_channel(config.LOG_CHANNEL_ID)
    if channel and channel != ctx.channel:
        try:
            await channel.send(embed=result)
        except discord.HTTPException:
            logger.exception("Falha ao publicar log no servidor %s", ctx.guild.id)
            result.set_footer(
                text="Alteração salva. Falha ao enviar o registro para o canal de logs."
            )
    await ctx.send(embed=result)


async def update_role(ctx, member, role_id, *, remove=False):
    role = ctx.guild.get_role(role_id)
    if role is None or not role.is_assignable():
        raise GameError(
            "Cargo indisponível. Verifique o ID, a hierarquia e a permissão de gerenciar cargos."
        )
    # O evento de mudança de cargo pode chegar depois de um segundo comando.
    member = await ctx.guild.fetch_member(member.id)
    if (role in member.roles) != remove:
        raise GameError("O membro não tem esse cargo." if remove else "O membro já tem esse cargo.")
    change = member.remove_roles if remove else member.add_roles
    await change(role, reason=f"Murata • {ctx.command} • {ctx.author.id}")


async def interaction_error(interaction, error):
    text = str(error) if isinstance(error, GameError) else "Não consegui atualizar o painel."
    if not isinstance(error, GameError):
        logger.error("Falha na interação", exc_info=error)
    if interaction.response.is_done():
        await interaction.followup.send(text, ephemeral=True)
    else:
        await interaction.response.send_message(text, ephemeral=True)


class GameView(discord.ui.View):
    async def on_error(self, interaction, error, item):
        await interaction_error(interaction, error)


class OwnerView(GameView):
    def __init__(self, owner, timeout=300):
        super().__init__(timeout=timeout)
        self.owner = owner

    async def interaction_check(self, interaction):
        if interaction.user.id != self.owner:
            await interaction.response.send_message(
                "Abra seu próprio painel para usar os botões.", ephemeral=True
            )
            return False
        return True
