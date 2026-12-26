import asyncio
import time
from uuid import uuid4

import discord

import config
from game import GameError
from utils import PANEL_DB_WAIT, GameView, OwnerView, allowed, embed, role_ids

from .bosses import hunt_action
from .catalogo import FILTERS
from .fluxo import buy_scroll
from .paineis import render
from .regras import RANKS, RULES, available, destinations
from .treinos import group_start, training_info

PAGES = {
    "inicio": "🏠 Central",
    "ativa": "⚔️ Missão ativa",
    "catalogo": "📋 Procurar missões",
    "mural": "📌 Mural",
    "wiki": "📖 Wiki de missões",
    "caca": "👹 Caça narrada",
    "registro": "📖 Registro",
    "rank": "🎖️ Rank",
    "semanal": "🌙 Semanal",
    "boss": "👹 Bosses",
    "treinos": "🥋 Treinos",
    "diaria": "☀️ Diária",
    "loja": "📜 Loja",
    "eventos": "🧧 Eventos",
    "historico": "📖 Histórico",
}


def summary(data):
    return (
        f"🎖️ **{data['concluidas']}** missões • **{25 - data['concluidas'] % 25}** para o próximo marco\n"
        f"🪙 **{data['tokens']}** tokens • 📜 **{data['pergaminhos']}** pergaminhos • **{data['corpos']}** corpos\n"
        f"Nível local **{data['nivel']}** • Money local **{data['dinheiro']}**"
    )


SECTIONS = {"rank", "semanal", "diaria", "loja", "treinos", "eventos", "historico"}


class Central(OwnerView):
    def __init__(
        self, bot, member, page="inicio", index=1, *, category="todas", key="", answers=()
    ):
        super().__init__(member.id)
        self.bot = bot
        self.guild_id = member.guild.id
        self.page = page
        self.index = index
        self.filter = category
        self.key = key
        self.answers = answers
        self.busy = False
        self.test = config.in_test_mode(member.guild.id)

    def remaining(self, data, field):
        stamp = data[field + "_ate"]
        return f"<t:{stamp}:R>" if not self.test and stamp > time.time() else "Disponível"

    def button(self, title, target, row, *, style=discord.ButtonStyle.secondary, disabled=False):
        emoji, label = title.split(" ", 1)
        button = discord.ui.Button(
            label=label, emoji=emoji, style=style, row=row, disabled=disabled
        )
        if target.startswith("train:") or target in ("treinos", "inicio"):
            button.custom_id = "treino:" + uuid4().hex

        async def click(interaction):
            await self.navigate(interaction, target)

        button.callback = click
        self.add_item(button)

    def select(self, placeholder, options, prefix, row):
        control = discord.ui.Select(placeholder=placeholder, options=options, row=row)

        async def pick(interaction):
            value = interaction.data["values"][0]
            if value not in {opt.value for opt in options}:
                raise GameError("Essa opção não está nesta página.")
            await self.navigate(interaction, prefix + value)

        control.callback = pick
        self.add_item(control)

    async def show(self, member, notice="", *, channel=None):
        if self.page in SECTIONS:
            return await self.section(member, notice)
        guild = member.guild.id
        if channel is None:
            channel = discord.Object(id=config.EXCLUSIVE_CHANNELS.get(guild, 0))
        async with self.bot.db.session(
            guild,
            actor=member.id if self.page == "historia" else None,
            command="missao",
            wait_timeout=PANEL_DB_WAIT,
        ) as db:
            result = await render(self, db, member, channel)
        if self.test:
            place = f"  •  <#{config.TEST_CHANNEL_ID}>" if config.has_test_channel(guild) else ""
            result.description = (result.description or "") + f"\n🧪 Teste sem espera{place}"
            result.set_footer(
                text="🌙 Night Vision  •  Dados isolados  ·  Sem exigência de cargo ou nível"
            )
        return result

    async def section(self, member, notice):
        uid = member.id
        guild_id = member.guild.id
        async with self.bot.db.session(guild_id, wait_timeout=PANEL_DB_WAIT) as db:
            data = await db.progress(uid)
            bindings = await db.mission_channels()
            message = await db.panel_message("luta", uid)
            active = await db.panel("luta", uid) if message else None
            row = await db.training(uid)
            if self.page == "historico":
                history = await db.activities(uid, self.index)
        keys = available(role_ids(member), self.test)
        page = self.page
        result = embed(
            "🌙 Night Vision • " + PAGES[page],
            f"{member.mention}\n" + summary(data),
            0x4561B9,
        )
        if notice:
            result.add_field(name="Atualização", value=notice, inline=False)
        if self.test:
            place = f" em <#{config.TEST_CHANNEL_ID}>" if config.has_test_channel(guild_id) else ""
            result.description += (
                f"\n🧪 Teste{place} • todas as rotas liberadas, sem espera entre missões."
            )
            result.set_footer(
                text="🧪 Dados de teste isolados • os requisitos e intervalos abaixo valem no jogo oficial"
            )
        if active:
            quest = active.get("quest")
            label = (
                "Luta livre"
                if not quest
                else f"{quest['name']} • etapa {quest['stage'] + 1}/{len(quest['stages'])}"
            )
            if quest:
                label += f" • [Abrir batalha](https://discord.com/channels/{member.guild.id}/{quest['channel']}/{message})"
            result.add_field(
                name="Em andamento",
                value=label + "\n`!missao retomar` • `!missao abandonar`",
                inline=False,
            )
        if page == "rank":
            result.add_field(
                name="Próxima missão • " + self.remaining(data, "rank"),
                value="20 min para humanos e 40 min para onis. A cada 25 vitórias, +50K nos atributos e 2 rolls all (1 de prodígio). Pergaminho em 96+ no d100.",
                inline=False,
            )
            lines = []
            for key in keys:
                mission = RANKS[key]
                place = (
                    ", ".join(f"<#{c}>" for c in destinations(key, bindings, guild_id))
                    or "Canal pendente"
                )
                if not self.test:
                    lines.append(
                        f"**{mission['name']}** • {place} • " + " → ".join(mission["enemies"])
                    )
            if not self.test:
                result.add_field(
                    name="Destinos",
                    value="\n".join(lines) or "Nenhum rank disponível com seus cargos.",
                    inline=False,
                )
            result.add_field(
                name="Rotas em teste",
                value="Sequências provisórias de NPCs. Selecione uma missão para começar.",
                inline=False,
            )
            if keys and not active:
                self.select(
                    "Iniciar missão de rank",
                    [
                        discord.SelectOption(
                            label=RANKS[k]["name"], value=k, description=RANKS[k]["title"]
                        )
                        for k in keys
                    ],
                    "start:",
                    0,
                )
        elif page == "semanal":
            channels = destinations("semanal", bindings, guild_id)
            place = (
                "Em " + " ou ".join(f"<#{c}>" for c in sorted(channels))
                if channels
                else "Na categoria **Missão Semanal**"
            )
            result.add_field(
                name="Nível 15 • " + self.remaining(data, "semanal"),
                value=f"{place}, derrote os dois NPCs com uma só escola. A vitória rende os tokens dos dois mais 2. Fugir ou resetar bloqueia por 3 dias.\nCada habilidade soma 25K à vida de cada NPC. Escola mítica soma 100K. Atributos de base em teste.",
                inline=False,
            )
            if not active:
                if self.test:
                    self.button("⚔️ Caçador", "start:semanal-humano", 0)
                    self.button("🩸 Oni", "start:semanal-oni", 0)
                else:
                    self.button("⚔️ Iniciar semanal", "start:semanal", 0)
        elif page == "diaria":
            result.add_field(
                name=self.remaining(data, "diaria"),
                value="Inimigo aleatório para praticar. Sem prêmios de rank. Renovação 24 h após vencer.",
                inline=False,
            )
            if not active:
                self.button("⚔️ Praticar", "start:diaria", 0)
        elif page == "loja":
            free = config.has_test_channel(guild_id)
            price = "sem custo no teste" if free else "5 tokens"
            result.add_field(
                name=f"Pergaminho Místico • {price}",
                value=f"Gaste um pergaminho por invocação ou aumento de raridade. Loja do servidor em <#{RULES['shop']}>.",
                inline=False,
            )
            self.button(
                "📜 Obter grátis" if free else "📜 Comprar por 5 tokens",
                "comprar",
                0,
                style=discord.ButtonStyle.success,
            )
        elif page == "eventos":
            result.add_field(
                name="Batalhas programadas",
                value=f"A equipe seleciona os participantes e anuncia os eventos em <#{RULES['events']}>.",
                inline=False,
            )
        elif page == "treinos":
            result.add_field(name="Treino atual", value=training_info(row), inline=False)
            if row:
                self.button("✅ Concluir", "train:concluir", 0, style=discord.ButtonStyle.success)
                self.button("✖️ Cancelar", "train:cancelar", 0, style=discord.ButtonStyle.danger)
                if self.test:
                    self.button("🧪 Simular fim", "train:simular", 0)
            else:
                result.add_field(
                    name="Básico • " + self.remaining(data, "basico"),
                    value="+10K ao final. Escolha de 1 a 5 horas com `!treino basico 3`. Espera de 12 h.",
                    inline=False,
                )
                result.add_field(
                    name="Pesado • " + self.remaining(data, "pesado"),
                    value="10 minutos sem outras ações • +10K ou +20K para prodígios. Espera de 16 h.",
                    inline=False,
                )
                result.add_field(
                    name="Em grupo",
                    value="`!treino grupo 1` abre um convite. +20K e um roll por hora. Humanos usam espada de madeira.",
                    inline=False,
                )
                self.button("🥋 Básico • 1 h", "train:basico", 0)
                self.button("💪 Pesado • 10 min", "train:pesado", 0)
        elif page == "historico":
            if not history:
                result.add_field(name="Sem registros", value="Seus resultados aparecerão aqui.")
            for stamp, name, outcome, detail in history:
                result.add_field(
                    name=f"{name} • {outcome}",
                    value=f"<t:{stamp}:f> • {detail}"[:1024],
                    inline=False,
                )
            if self.index > 1:
                self.button("⬅️ Anteriores", "prev", 0)
            if len(history) == 5:
                self.button("➡️ Próximos", "next", 0)
        self.button("🏠 Central", "inicio", 1)
        return result

    def next_view(self, member, target):
        if target in ("prev", "next", "voltar"):
            page = self.page
            if target == "voltar":
                page = "mural" if self.filter == "mural" else "catalogo"
            step = {"prev": -1, "next": 1}.get(target, 0)
            return Central(self.bot, member, page, max(1, self.index + step), category=self.filter)
        if target.startswith("filtro:"):
            category = target.split(":", 1)[1]
            if category == "boss":
                return Central(self.bot, member, "caca")
            if category not in FILTERS:
                raise GameError("Filtro inválido.")
            return Central(self.bot, member, "catalogo", category=category)
        if target.startswith("detalhe:"):
            key = target.split(":", 1)[1]
            category = "mural" if self.page == "mural" else self.filter
            return Central(self.bot, member, "detalhe", self.index, category=category, key=key)
        if target in ("jogar", "acerto", "erro"):
            answers = () if target == "jogar" else (*self.answers, target == "acerto")
            return Central(self.bot, member, "historia", key=self.key, answers=answers)
        if target == "mundial" and not self.test:
            target = "eventos"
        return Central(self.bot, member, target)

    async def navigate(self, interaction, target):
        if self.busy or self.is_finished():
            raise GameError("Esse menu já foi atualizado.")
        self.busy = True
        try:
            member = interaction.user
            channel = interaction.channel
            if target == "fechar":
                await interaction.response.edit_message(
                    embed=embed("🌙 Central fechada", "Use `!missao` para abrir novamente."),
                    view=None,
                )
            elif target.startswith("start:"):
                await self.bot.get_cog("Batalhas").start_mission(
                    member, channel, target[6:], interaction=interaction
                )
            else:
                notice = ""
                if target == "comprar":
                    async with self.bot.db.session(
                        member.guild.id, actor=member.id, command=target, wait_timeout=PANEL_DB_WAIT
                    ) as db:
                        await buy_scroll(db, member.id)
                    notice = (
                        "Você recebeu um Pergaminho Místico."
                        if config.has_test_channel(member.guild.id)
                        else "Você comprou um Pergaminho Místico por 5 tokens."
                    )
                    target = "loja"
                elif target.startswith("train:"):
                    notice = await self.bot.get_cog("Missoes").training_action(
                        member, channel.id, target[6:]
                    )
                    target = "treinos"
                elif target in ("invocar", "invocar-gratis"):
                    if not config.in_test_mode(member.guild.id):
                        raise GameError("A invocação solo pelo painel é exclusiva dos testes.")
                    async with self.bot.db.session(
                        member.guild.id, actor=member.id, command="boss", wait_timeout=PANEL_DB_WAIT
                    ) as db:
                        if (
                            target == "invocar-gratis"
                            and (await db.progress(member.id))["pergaminhos"]
                        ):
                            raise GameError("Seu saldo mudou. Reabra a caça para conferir o custo.")
                        await hunt_action(db, member, channel, "invocar", members=[member])
                    target = "caca"
                view = self.next_view(member, target)
                card = await view.show(member, notice, channel=channel)
                # O resultado já pode estar salvo se a edição da mensagem falhar.
                self.stop()
                await interaction.response.edit_message(embed=card, view=view)
                return
            self.stop()
        finally:
            self.busy = False


class GroupInvite(GameView):
    def __init__(self, leader, hours):
        super().__init__(timeout=300)
        self.leader = leader.id
        self.people = [leader.id]
        self.hours = hours
        self.lock = asyncio.Lock()

    def card(self):
        return embed(
            f"🥋 Duelo amistoso • {self.hours} h",
            " • ".join(f"<@{uid}>" for uid in self.people)
            + "\nEntre pelo botão. O líder inicia com 2 a 10 participantes. Apenas espada de madeira para humanos.",
        )

    @discord.ui.button(label="Entrar ou sair", style=discord.ButtonStyle.primary)
    async def join(self, interaction, button):
        async with self.lock:
            uid = interaction.user.id
            if self.is_finished() or uid == self.leader:
                raise GameError("O líder já participa do treino.")
            if uid in self.people:
                self.people.remove(uid)
            elif len(self.people) < 10:
                self.people.append(uid)
            else:
                raise GameError("O grupo já está cheio.")
            await interaction.response.edit_message(embed=self.card(), view=self)

    @discord.ui.button(label="Começar", style=discord.ButtonStyle.success)
    async def start(self, interaction, button):
        async with self.lock:
            if (
                self.is_finished()
                or interaction.user.id != self.leader
                or not allowed(interaction.guild_id)
            ):
                raise GameError("Somente o líder pode iniciar o treino.")
            members = [interaction.guild.get_member(uid) for uid in self.people]
            if not all(members):
                raise GameError("Um participante está indisponível. Abra outro convite.")
            async with interaction.client.db.session(
                interaction.guild_id,
                actor=self.leader,
                command="treino",
                wait_timeout=PANEL_DB_WAIT,
            ) as db:
                text = await group_start(db, members, interaction.channel_id, self.hours)
            self.stop()
            await interaction.response.edit_message(
                embed=embed("🥋 Treino em grupo", text), view=None
            )
