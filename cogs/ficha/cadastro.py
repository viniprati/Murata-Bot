import discord

from game import GameError, image_url
from utils import PANEL_DB_WAIT, OwnerView, embed, interaction_error

FIELDS = (
    ("nome", "Nome do personagem", 80),
    ("idade", "Idade", 24),
    ("genero", "Gênero", 48),
    ("historia", "História", 800),
    ("imagem", "Imagem padrão (link HTTP ou HTTPS)", 2048),
)


def identity(data):
    return " · ".join(data[k] for k in ("nome", "idade", "genero") if data[k])


class Registration(OwnerView):
    def __init__(self, ctx, profile):
        super().__init__(ctx.author.id)
        self.guild_id = ctx.guild.id
        self.db = ctx.bot.db
        self.profile = profile or {}

    @discord.ui.button(label="Preencher ficha", style=discord.ButtonStyle.primary)
    async def fill(self, interaction, button):
        await interaction.response.send_modal(ProfileForm(self))


class ProfileForm(discord.ui.Modal, title="Ficha do personagem"):
    def __init__(self, panel):
        super().__init__(timeout=300)
        self.panel = panel
        self.inputs = {}
        for key, label, size in FIELDS:
            field = discord.ui.TextInput(
                custom_id=key,
                default=panel.profile.get(key),
                max_length=size,
                required=key == "nome",
                style=discord.TextStyle.paragraph if key == "historia" else discord.TextStyle.short,
            )
            self.inputs[key] = field
            self.add_item(discord.ui.Label(text=label, component=field))

    async def on_submit(self, interaction):
        if interaction.guild_id != self.panel.guild_id or interaction.user.id != self.panel.owner:
            raise GameError("Abra sua própria ficha.")
        data = {k: field.value.strip() for k, field in self.inputs.items()}
        if not data["nome"]:
            raise GameError("Preencha o nome do personagem.")
        preview = embed("Confira antes de publicar", identity(data))
        if data["historia"]:
            preview.add_field(name="História", value=data["historia"])
        if data["imagem"]:
            data["imagem"] = image_url(data["imagem"])
            preview.set_image(url=data["imagem"])
        await interaction.response.send_message(
            embed=preview, view=ConfirmProfile(self.panel, data), ephemeral=True
        )

    async def on_error(self, interaction, error):
        await interaction_error(interaction, error)


class ConfirmProfile(OwnerView):
    def __init__(self, panel, data):
        super().__init__(panel.owner, timeout=120)
        self.panel = panel
        self.data = data

    @discord.ui.button(label="Confirmar", style=discord.ButtonStyle.success)
    async def confirm(self, interaction, button):
        if self.is_finished() or interaction.guild_id != self.panel.guild_id:
            raise GameError("Este cadastro expirou.")
        async with self.panel.db.session(self.panel.guild_id, wait_timeout=PANEL_DB_WAIT) as db:
            if self.is_finished():
                raise GameError("Este cadastro expirou.")
            await db.save_profile(self.owner, self.data, self.panel.profile.get("revisao", 0))
        self.stop()
        await interaction.response.edit_message(
            content="Ficha salva. Use `!status` para consultar.", embed=None, view=None
        )

    @discord.ui.button(label="Cancelar")
    async def cancel(self, interaction, button):
        self.stop()
        await interaction.response.edit_message(
            content="Cadastro cancelado.", embed=None, view=None
        )
