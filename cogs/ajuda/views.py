"""Índice, busca e navegação da ajuda. Os exemplos nunca executam comandos."""

import asyncio
import re
from contextlib import suppress

import discord

import config
from cogs.tecnicas.catalog import (
    BREATHS,
    CATEGORIES,
    GUIDES,
    category_key,
    technique_key,
)
from game import GameError, normalize
from utils import GameModal, OwnerView, allowed, embed

from .guias import guides

# Comandos que compartilham o mesmo manipulador ou aparecem em vários guias.
TOPICS = {
    "ajuda": "inicio",
    "primeiros passos": "inicio",
    "comecar": "inicio",
    "status": "ficha",
    "leaderboard": "ficha",
    "registrador": "equipe",
    "lenda": "maestrias",
    "lendas": "maestrias",
    "criarficha": "ficha",
    "apoiador": "ficha",
    "perfil": "ficha",
    "inv": "inventario",
    "itens": "inventario",
    "invhab": "habilidades",
    "equipamento": "equipamentos",
    "hablist": "habilidades",
    "habilidade": "habilidades",
    "guia": "tecnicas",
    "tecnica": "tecnicas",
    "respiracao": "tecnicas",
    "kekkijutsu": "tecnicas",
    "luta": "combate",
    "golpes": "combate",
    "batalha": "combate",
    "missao": "missoes",
    "treino": "treinos",
    "boss": "bosses",
    "loja": "bosses",
    "semanal": "missoes",
    "narrador": "narracao",
}


def lookup(bot, pages, query):
    """Resolve tópicos, exemplos e aliases apenas entre os guias visíveis."""
    text = " ".join(normalize(query).lstrip("!-").split())
    if not text:
        return "inicio"
    if text in pages:
        return text
    for key, page in pages.items():
        if text == normalize(page.title):
            return key
    command, _, args = text.partition(" ")
    if command == "marca" and args:
        return "tecnicas"
    if command in ("boss", "caca-boss") and args and "narracao" in pages:
        return "narracao"
    if command in ("missao", "missoes") and args in ("treinos", "boss", "loja"):
        return "treinos" if args == "treinos" else "bosses"
    registered = bot.get_command(command)
    canonical = registered.name if registered else command
    topic = TOPICS.get(text) or TOPICS.get(command) or TOPICS.get(canonical)
    if topic in pages:
        return topic
    # As páginas de equipe mostram somente os campos autorizados para o membro.
    for key, page in pages.items():
        if key == "inicio":
            continue
        for title, body in page.fields:
            if text == normalize(title):
                return key
            examples = re.findall(r"`!([^\s`]+)", body)
            if command in examples or canonical in examples:
                return key
    return None


def technique_tip(query, prefix):
    """Para um golpe específico, aponta o guia correspondente sem ativá-lo."""
    name = technique_key(query).removeprefix("guia-")
    for school in GUIDES:
        category = BREATHS.get(school, school)
        if name in CATEGORIES.get(category, ()) or category_key(name) == school:
            return f"Abra `{prefix}guia {school}` para consultar as formas e os requisitos dessa escola."
    return None


class GuideSearch(GameModal, title="Buscar no guia"):
    topic = discord.ui.TextInput(
        label="Comando ou assunto", placeholder="Ex. doar, !agua1, missão semanal", max_length=80
    )

    def __init__(self, panel):
        super().__init__(timeout=120)
        self.panel = panel

    async def on_submit(self, interaction):
        if not await self.panel.interaction_check(interaction):
            return
        self.panel.check_panel(interaction)
        pages = guides(interaction.user)
        key = lookup(self.panel.bot, pages, self.topic.value)
        if key is None:
            await interaction.response.send_message(
                "Não encontrei esse assunto nos seus guias. Tente o nome de um comando, como `doar`, ou escolha um tema no menu.",
                ephemeral=True,
            )
            return
        await self.panel.open_page(interaction, key, self.topic.value)


class HelpView(OwnerView):
    def __init__(self, ctx):
        super().__init__(ctx.author.id)
        self.bot = ctx.bot
        self.guild_id = ctx.guild.id
        self.prefix = ctx.prefix
        self.message = None
        self.updating = asyncio.Lock()

    async def send(self, ctx, query):
        pages = guides(ctx.author)
        key = lookup(self.bot, pages, query)
        result = self.render(pages, key or "inicio", query)
        if key is None:
            result.description = (
                "Não encontrei esse assunto. Escolha um guia abaixo ou tente **Buscar**."
            )
        self.message = await ctx.send(embed=result, view=self)

    def render(self, pages, key, query=""):
        current = pages[key]
        keys = list(pages)
        index = keys.index(key)
        intro = (
            "Escolha um guia no menu ou toque em **Buscar** para localizar um comando."
            if key == "inicio"
            else current.hint + "."
        )
        if key == "tecnicas" and query:
            intro = technique_tip(query, self.prefix) or intro
        result = embed(f"{current.icon} {current.title}", intro, current.color)
        if config.has_test_channel(self.guild_id):
            result.description = (
                "🧪 **Modo de teste** • Todos os comandos estão liberados. As fichas são de teste e os cargos são simulados. "
                "Aqui você pode repetir missões sem espera e usar rolls, itens e pergaminhos grátis. As regras abaixo descrevem o jogo oficial.\n"
                + intro
            )
        avatar = getattr(self.bot.user, "display_avatar", None)
        result.set_author(
            name="NIGHT VISION   •   GUIA DO BOT", icon_url=avatar.url if avatar else None
        )
        command = normalize(query).lstrip("!-").partition(" ")[0]
        for title, body in current.fields:
            if command and command in re.findall(r"`!([^\s`]+)", body):
                title = "🔎 " + title
            result.add_field(name=title, value=body.replace("`!", f"`{self.prefix}"), inline=False)
        if key == "inicio":
            # Atalhos curtos para a equipe. Os exemplos administrativos ficam nos guias.
            for shortcut in ("equipe", "registros"):
                if shortcut in pages:
                    result.add_field(
                        name=pages[shortcut].title, value=f"`{self.prefix}ajuda {shortcut}`"
                    )
            if "gestao" in pages:
                for title, _ in pages["gestao"].fields:
                    if title in ("Vagas", "Recomeçar"):
                        result.add_field(
                            name=title, value=f"`{self.prefix}ajuda {normalize(title)}`"
                        )
        result.set_footer(
            text=f"Guia {index + 1} de {len(keys)}  •  Prefixos ! e -  •  Reabra com {self.prefix}ajuda {key if index else ''}".rstrip()
        )
        self.clear_items()
        menu = discord.ui.Select(
            placeholder="Escolha um guia",
            options=[
                discord.SelectOption(
                    label=g.title, emoji=g.icon, value=name, description=g.hint, default=name == key
                )
                for name, g in pages.items()
            ],
            row=0,
        )
        menu.callback = self.choose
        self.add_item(menu)
        if key == "inicio":
            for dest, label in (("ficha", "Ficha"), ("combate", "Combate"), ("missoes", "Missões")):
                self.link(dest, pages[dest].icon, label, discord.ButtonStyle.primary)
        else:
            self.link(keys[index - 1], "◀️", "Anterior", disabled=index == 1)
            self.link("inicio", "🏠", "Início", discord.ButtonStyle.primary)
            last = index == len(keys) - 1
            self.link(key if last else keys[index + 1], "▶️", "Próximo", disabled=last)
        search = discord.ui.Button(label="Buscar", emoji="🔍", row=1)
        search.callback = self.search
        self.add_item(search)
        return result

    def link(
        self, destination, icon, label, style=discord.ButtonStyle.secondary, *, disabled=False
    ):
        button = discord.ui.Button(label=label, emoji=icon, style=style, row=1, disabled=disabled)

        async def click(interaction):
            await self.open_page(interaction, destination)

        button.callback = click
        self.add_item(button)

    def check_panel(self, interaction):
        if (
            self.is_finished()
            or interaction.guild_id != self.guild_id
            or not allowed(self.guild_id)
        ):
            raise GameError(f"Abra outro guia com `{self.prefix}ajuda`.")

    async def choose(self, interaction):
        await self.open_page(interaction, interaction.data["values"][0])

    async def search(self, interaction):
        self.check_panel(interaction)
        await interaction.response.send_modal(GuideSearch(self))

    async def open_page(self, interaction, key, query=""):
        self.check_panel(interaction)
        if self.updating.locked():
            raise GameError("O guia está sendo atualizado. Aguarde um instante.")
        async with self.updating:
            pages = guides(interaction.user)
            # Uma mudança de cargo também deve remover as opções antigas do menu.
            card = self.render(pages, key if key in pages else "inicio", query)
            await interaction.response.edit_message(embed=card, view=self)

    async def on_timeout(self):
        if self.message:
            async with self.updating:
                with suppress(discord.HTTPException):
                    await self.message.edit(view=None)
