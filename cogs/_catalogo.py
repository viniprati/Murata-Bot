"""Navegação dos catálogos públicos, controlada por quem executou o comando."""

import asyncio
from typing import ClassVar

import discord

from game import GameError
from utils import PANEL_DB_WAIT, OwnerView


class CatalogView(OwnerView):
    tabs: ClassVar[dict[str, str]]

    def __init__(self, ctx):
        super().__init__(ctx.author.id)
        self.db = ctx.bot.db
        self.guild = ctx.guild
        self.prefix = ctx.prefix
        self.updating = asyncio.Lock()
        for key, title in self.tabs.items():
            emoji, label = title.split(" ", 1)
            button = discord.ui.Button(emoji=emoji, label=label, custom_id=key)
            button.callback = self.navigate
            self.add_item(button)

    async def page(self, key, *, wait_timeout):
        raise NotImplementedError

    async def render(self, key, *, wait_timeout=None):
        if key is not None and key not in self.tabs:
            raise GameError("Categoria desconhecida. Escolha um dos botões do catálogo.")
        card = await self.page(key, wait_timeout=wait_timeout)
        for button in self.children:
            button.style = (
                discord.ButtonStyle.primary
                if button.custom_id == key
                else discord.ButtonStyle.secondary
            )
        return card

    async def send(self, ctx, key=None):
        await ctx.send(embed=await self.render(key), view=self)

    async def navigate(self, interaction):
        if interaction.guild_id != self.guild.id or self.is_finished():
            raise GameError("Abra o catálogo novamente.")
        if self.updating.locked():
            raise GameError("O catálogo está sendo atualizado. Aguarde um instante.")
        async with self.updating:
            result = await self.render(interaction.data["custom_id"], wait_timeout=PANEL_DB_WAIT)
            await interaction.response.edit_message(embed=result, view=self)
