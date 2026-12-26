import logging
from weakref import WeakValueDictionary

import discord
from discord.ext import commands

import config
from database.bot import BotDatabase
from game import GameError, normalize
from utils import message_allowed

logger = logging.getLogger("murata")


class Murata(commands.Bot):
    def __init__(self, path=config.DATABASE_PATH):
        intents = discord.Intents.default()
        intents.message_content = True
        intents.members = True
        super().__init__(
            command_prefix=config.PREFIXES,
            intents=intents,
            case_insensitive=True,
            allowed_mentions=discord.AllowedMentions.none(),
            help_command=None,
            activity=discord.Game("Night Vision • !ajuda"),
        )
        self.db = BotDatabase(path)
        self.role_locks = WeakValueDictionary()
        self.add_check(message_allowed)

    async def get_prefix(self, message, /):
        if message.content.startswith("."):
            word = message.content.split(maxsplit=1)[0][1:]
            if normalize(word) in ("missao", "missoes"):
                return "."
        return await super().get_prefix(message)

    async def get_context(self, origin, /, *, cls=commands.Context):
        ctx = await super().get_context(origin, cls=cls)
        if ctx.command is None and ctx.invoked_with:
            ctx.invoked_with = normalize(ctx.invoked_with)
            ctx.command = self.get_command(ctx.invoked_with)
        return ctx

    async def setup_hook(self):
        await self.db.open()
        for entry in sorted((config.ROOT / "cogs").iterdir()):
            if entry.name.startswith("_"):
                continue
            if entry.suffix == ".py" or (entry / "__init__.py").is_file():
                await self.load_extension(f"cogs.{entry.stem}")
        logger.info("SQLite pronto. %d módulos carregados.", len(self.extensions))

    async def close(self):
        try:
            await super().close()
        finally:
            await self.db.close()

    async def on_ready(self):
        logger.info("Murata conectado como %s", self.user)

    async def on_command_error(self, ctx, error):
        cause = getattr(error, "original", error)
        if isinstance(cause, commands.CommandNotFound) or not message_allowed(ctx):
            return
        if isinstance(cause, GameError):
            text = str(cause)
        elif isinstance(cause, commands.CheckFailure):
            text = "Você não tem permissão para usar esse comando."
        elif isinstance(cause, commands.MemberNotFound):
            text = "Não encontrei esse membro no servidor. Use a menção ou o ID."
        elif isinstance(cause, commands.UserInputError):
            text = f"Confira os argumentos. Use `{ctx.prefix}{ctx.invoked_with} {ctx.command.signature}`."
        elif isinstance(cause, discord.Forbidden):
            text = "Não tenho permissão para essa ação. Confira meus cargos e permissões."
        else:
            logger.error("Erro em %s", ctx.command, exc_info=cause)
            text = "Ocorreu um erro. Confira o estado da ficha antes de tentar novamente."
        try:
            await ctx.send(f"⚠️ {text}")
        except discord.HTTPException:
            logger.warning("Não consegui responder no canal %s", ctx.channel.id)


if __name__ == "__main__":
    if not config.DISCORD_TOKEN:
        raise SystemExit("Defina DISCORD_TOKEN no ambiente ou no .env ao lado de main.py.")
    Murata().run(config.DISCORD_TOKEN, root_logger=True)
