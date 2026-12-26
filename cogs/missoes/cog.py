import time

import discord
from discord.ext import commands

import config
from cogs.ficha.views import ProfileView
from game import GameError, normalize
from utils import (
    PANEL_DB_WAIT,
    embed,
    guild_permission,
    interaction_allowed,
    message_allowed,
    registrar_only,
    report,
    require_embed,
)

from .bosses import hunt_action
from .ficha_teste import prepare_first_tester, prepare_sheet
from .fluxo import buy_scroll
from .regras import RANKS
from .treinos import train
from .views import PAGES, Central, GroupInvite, summary


class Missoes(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.heavy = {}

    async def cog_load(self):
        await prepare_first_tester(self.bot)
        # Um servidor movimentado não deve abrir uma transação a cada mensagem.
        self.heavy = await self.bot.db.heavy_trainings(int(time.time()))

    async def training_action(self, member, channel, action, hours=1):
        key = (member.guild.id, member.id)
        async with self.bot.db.session(
            member.guild.id, actor=member.id, command="treino", wait_timeout=PANEL_DB_WAIT
        ) as db:
            result = await train(db, member, channel, action, hours)
            active = await db.training(member.id)
        if active and active[0] == "pesado":
            self.heavy[key] = active[2] + 600
        else:
            self.heavy.pop(key, None)
        return result

    @commands.command(aliases=["missao", "missão", "missões"], ignore_extra=False)
    async def missoes(self, ctx, opcao: str = "inicio"):
        """Abre a central, inicia uma missão específica ou recupera o combate."""
        require_embed(ctx)
        key = normalize(opcao)
        key = {
            "comuns": "rank",
            "procurar": "catalogo",
            "diarias": "diaria",
            "contratos": "mural",
            "bosses": "boss",
            "abandonar": "reset",
            "iniciar-semanal": "semanal-auto",
        }.get(key, key)
        if key == "ficha":
            if (
                not config.has_test_channel(ctx.guild.id)
                or ctx.channel.id != config.TEST_CHANNEL_ID
            ):
                raise GameError(
                    "A ficha de treino só está disponível no canal de testes da Night Vision."
                )
            await prepare_sheet(self.bot, ctx.author.id)
            view = ProfileView(ctx, ctx.author)
            await ctx.send(embed=await view.page("status"), view=view)
            return
        battles = self.bot.get_cog("Batalhas")
        if key in ("retomar", "reset"):
            await battles.open_panel(ctx, "luta", ctx.author.id, key)
            return
        if key in PAGES or key in ("recomendadas", "mundial"):
            if key == "recomendadas":
                view = Central(self.bot, ctx.author, "catalogo", category=key)
            else:
                if key == "mundial" and not config.in_test_mode(ctx.guild.id):
                    key = "eventos"
                view = Central(self.bot, ctx.author, key)
            await ctx.send(embed=await view.show(ctx.author, channel=ctx.channel), view=view)
            return
        if key == "semanal-auto":
            key = "semanal"
        await battles.start_mission(ctx.author, ctx.channel, key, ctx=ctx)

    @commands.command(name="pergaminho", ignore_extra=False)
    async def scroll(self, ctx):
        """Compra um Pergaminho Místico por cinco tokens."""
        require_embed(ctx)
        async with self.bot.db.session(
            ctx.guild.id, actor=ctx.author.id, command="pergaminho"
        ) as db:
            data = await buy_scroll(db, ctx.author.id)
        await ctx.send(embed=embed("📜 Pergaminho comprado", summary(data)))

    @commands.command(
        aliases=["treino-pesado", "treino-basico", "treino-grupo", "treinos"], ignore_extra=False
    )
    async def treino(self, ctx, acao: str = "", horas: int = 1):
        require_embed(ctx)
        if "-" in ctx.invoked_with:
            if acao:
                if not acao.isdecimal() or len(acao) > 1:
                    raise GameError("Informe de 1 a 5 horas.")
                horas = int(acao)
            acao = ctx.invoked_with.lower().split("-")[-1]
        if not acao:
            view = Central(self.bot, ctx.author, "treinos")
            await ctx.send(embed=await view.show(ctx.author), view=view)
            return
        if normalize(acao) == "grupo":
            if not 1 <= horas <= 5:
                raise GameError("Escolha de 1 a 5 horas.")
            view = GroupInvite(ctx.author, horas)
            await ctx.send(embed=view.card(), view=view)
            return
        text = await self.training_action(ctx.author, ctx.channel.id, acao, horas)
        await ctx.send(embed=embed("🥋 Treinos", text))

    @commands.command(aliases=["caca-boss", "caça-boss"])
    async def boss(self, ctx, acao: str = "ver", *, args: str = ""):
        require_embed(ctx)
        action = normalize(acao)
        if action == "invocar":
            members = [await commands.MemberConverter().convert(ctx, arg) for arg in args.split()]
        else:
            members = []
        option = int(args) if args in ("1", "2") else 0
        if action not in ("invocar", "elevar", "escolher") and args:
            raise GameError("Consulte `!boss` para ver a caça neste canal.")
        async with self.bot.db.session(ctx.guild.id, actor=ctx.author.id, command="boss") as db:
            result = await hunt_action(db, ctx.author, ctx.channel, action, option, members)
        await ctx.send(embed=result)

    @commands.command(ignore_extra=False)
    @registrar_only()
    async def nivelmissao(self, ctx, membro: discord.Member, nivel: int):
        """Registra o nível local após conferir o nível no Arcane."""
        if not 0 <= nivel <= 999999:
            raise GameError("Nível inválido.")
        async with self.bot.db.admin(ctx.guild.id, ctx.author.id, "nivelmissao") as db:
            data = await db.progress(membro.id)
            old = data["nivel"]
            data["nivel"] = nivel
            await db.save_progress(membro.id, data)
            await db.audit(await db.character(membro.id), "nivel", old, nivel)
        await report(ctx, "Nível local de missões", f"{membro.mention} • {old} → {nivel}")

    @commands.command(ignore_extra=False)
    @registrar_only()
    async def logmissoes(self, ctx, membro: discord.Member, pagina: int = 1):
        """Consulta os comprovantes de missão e treino de um participante."""
        async with self.bot.db.session(ctx.guild.id) as db:
            history = await db.activities(membro.id, pagina)
            data = await db.progress(membro.id)
        result = embed(f"📖 Atividades • {membro.display_name}", summary(data))
        for stamp, name, outcome, detail in history:
            result.add_field(
                name=f"{name} • {outcome}", value=f"<t:{stamp}:f> • {detail}"[:1024], inline=False
            )
        result.set_footer(text=f"Página {pagina} • !logmissoes @membro {pagina + 1}")
        await ctx.send(embed=result)

    @commands.command(ignore_extra=False)
    @guild_permission("manage_guild")
    async def canalmissao(self, ctx, missao: str, acao: str = "definir"):
        """Define este canal como destino da missão ou o adiciona à lista de bosses."""
        if ctx.guild.id in config.EXCLUSIVE_CHANNELS and not config.has_test_channel(ctx.guild.id):
            raise GameError("Enquanto o canal for exclusivo, todas as missões acontecem aqui.")
        key = normalize(missao)
        if key not in RANKS and key not in ("semanal", "boss"):
            raise GameError("Use um identificador de rank, `semanal` ou `boss`.")
        async with self.bot.db.admin(ctx.guild.id, ctx.author.id, "canalmissao") as db:
            old = (await db.mission_channels()).get(key, set())
            if normalize(acao) == "padrao":
                await db.restore_mission(key)
                place = "configuração original"
            elif normalize(acao) == "definir":
                await db.bind_mission(key, ctx.channel.id)
                place = ctx.channel.mention
            else:
                raise GameError("Escolha definir ou padrão.")
            await db.audit(None, key, str(sorted(old)), place)
        if config.has_test_channel(ctx.guild.id):
            place += " • Simulação. O bot continua restrito a este canal."
        await report(ctx, "Canal de missão", f"**{key}** • {place}")

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.bot or not message_allowed(message):
            return
        if (message.guild.id, message.author.id) not in self.heavy:
            return
        # Não cancela o próprio comando de início, mesmo que o listener rode depois dele.
        parts = normalize(message.content).split()
        if (
            parts
            and parts[0][:1] in ("!", "-")
            and parts[0][1:] in ("treino", "treinos", "treino-pesado")
        ):
            return
        await self.interrupt(message.guild.id, message.author.id)

    @commands.Cog.listener()
    async def on_interaction(self, interaction):
        if not interaction_allowed(interaction) or interaction.user.bot:
            return
        # Os controles do próprio treino não contam como outra atividade.
        if (
            interaction.type == discord.InteractionType.component
            and interaction.data
            and interaction.data.get("custom_id", "").startswith("treino:")
        ):
            return
        await self.interrupt(interaction.guild_id, interaction.user.id)

    async def interrupt(self, guild, user):
        key = (guild, user)
        deadline = self.heavy.get(key)
        if deadline is None:
            return
        now = int(time.time())
        if now < deadline:
            async with self.bot.db.session(guild, actor=user, command="treino") as db:
                await db.interrupt_heavy(user, now)
        if self.heavy.get(key) == deadline:
            self.heavy.pop(key, None)
