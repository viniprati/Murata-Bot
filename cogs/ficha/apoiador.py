"""Demonstração de Apoiador no canal isolado. Nenhuma alteração de cargo."""

import calendar
import random
import time
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone

import discord

import config
from database.apoiador import Claim, current_claim, first_support, save_claim, select_prize
from game import BASIC_ROLLS, GameError, main_stats
from utils import (
    PANEL_DB_WAIT,
    GameView,
    OwnerView,
    channel_allowed,
    embed,
    profile_roles,
    role_ids,
)

SUPPORTER = 1553176349261172826
RULES = "https://discord.com/channels/873215664553361478/1555706404025798736/1559603561267077185"
BRASILIA = timezone(timedelta(hours=-3))
GOLD = 0xEEB558
PRIZES = ("Reroll de habilidade", "Timeskip", "Up All")


@dataclass(frozen=True)
class Tier:
    rolls: int
    extra: int
    threshold: int
    kill: int | None
    human: int
    oni: int


# Os rolls de cada faixa somam-se aos cinco iniciais apenas. Valores de ficha em K.
TIERS = {
    0: Tier(5, 200, 700, None, 250, 300),
    1: Tier(8, 250, 650, None, 250, 300),
    3: Tier(10, 350, 600, 900, 375, 375),
    6: Tier(13, 400, 500, 800, 525, 450),
}


def milestone(start, months):
    date = datetime.fromtimestamp(start, BRASILIA)
    years, month = divmod(date.month - 1 + months, 12)
    year = date.year + years
    day = min(date.day, calendar.monthrange(year, month + 1)[1])
    return int(date.replace(year=year, month=month + 1, day=day).timestamp())


def tier_at(start, now):
    if start is None:
        return 0
    return next((m for m in reversed(TIERS) if now >= milestone(start, m)), 0)


def label(months):
    return {0: "Inicial", 1: "1 mês", 3: "3 meses", 6: "6 meses"}[months]


def check_profile(member):
    primary = getattr(member, "primary_guild", None)
    if not primary or primary.id is None:
        tag = "sem vínculo informado"
    elif primary.id != config.NIGHT_VISION_ID:
        tag = "outro servidor"
    elif primary.identity_enabled is True:
        tag = "Night Vision visível"
    elif primary.identity_enabled is False:
        tag = "Night Vision oculta"
    else:
        tag = "Night Vision vinculada, visibilidade indefinida"
    role = "presente" if SUPPORTER in role_ids(member) else "ausente"
    return f"Tag · **{tag}**\nCargo Apoiador · **{role}**"


def in_demo(guild, channel):
    return (
        config.has_test_channel(guild)
        and channel == config.TEST_CHANNEL_ID
        and channel_allowed(guild, channel)
    )


def demo_session(interaction):
    if not in_demo(interaction.guild_id, interaction.channel_id) or interaction.user.bot:
        raise GameError("Painel disponível apenas no canal de teste da Night Vision.")
    return interaction.client.db.sandbox.session(
        interaction.guild_id,
        actor=interaction.user.id,
        command="apoiador",
        wait_timeout=PANEL_DB_WAIT,
    )


def panel():
    return embed(
        "🌙 Apoiador da Night Vision",
        "Confira sua tag em **Minha fidelidade** ou resgate seu pacote inicial.\n\n"
        "🎲 **+5 Rolls All**  ·  **200K de Status Extra**\n"
        "🎁 Tire **700+** no d1000 e escolha um prêmio.",
        GOLD,
    ).set_footer(text="🧪 Teste aberto • 1 resgate por ficha • Sem alterar cargos")


def receipt(claim, *, repeated=False):
    tier = TIERS[claim.months]
    won = claim.roll >= tier.threshold
    text = (
        f"**{label(claim.months)}** · +{tier.rolls} Rolls All · +{tier.extra}K de Status Extra\n"
        f"Atributos principais garantidos até **{claim.cap}K**.\n\n"
        f"🎲 **{claim.roll}** / 1000  ·  Mínimo **{tier.threshold}**\n"
    )
    if tier.kill and claim.roll >= tier.kill:
        text += "⚔️ +1 kill extra\n"
    if claim.prize:
        text += f"🎁 **{claim.prize}** em `!itens`."
        if claim.prize != "Timeskip":
            text += " Vale de teste para validação pela equipe."
    elif won:
        text += "🎁 Você ganhou! Escolha um dos três prêmios abaixo."
    else:
        text += "O pacote está na sua ficha. Desta vez o dado ficou abaixo da meta do bônus."
    title = "Você já resgatou nesta ficha" if repeated else "Pacote de teste resgatado"
    return embed(title, text, GOLD).set_footer(text="Só no teste • Confira em !status e !itens")


async def claim_pack(db, member, interaction_id, now):
    existing = await current_claim(db, member.id)
    if existing:
        return existing, True
    months = tier_at(await first_support(db, member.id), now)
    tier = TIERS[months]
    roles = profile_roles(member)
    cap = tier.oni if config.ONI in roles else tier.human
    claim = Claim(interaction_id, months, random.randint(1, 1000), cap)
    player = await db.player(member.id)
    for field in main_stats(roles):
        player[field] = max(player[field], cap)
    for field in BASIC_ROLLS:
        player[field] += tier.rolls
    player["StatusExtra"] += tier.extra
    if tier.kill and claim.roll >= tier.kill:
        player["Kills"] += 1
    await save_claim(db, member.id, claim)
    await db.save(member.id, player)
    await db.record_activity(
        member.id, now, "apoiador", "Apoiador • teste", "Resgate", receipt(claim).description
    )
    return claim, False


async def award(db, user, claim_id, prize):
    claim = await current_claim(db, user)
    if not claim or claim.interaction != claim_id:
        raise GameError("Essa ficha foi reiniciada. Abra o resgate novamente.")
    if prize not in PRIZES or claim.roll < TIERS[claim.months].threshold:
        raise GameError("Prêmio indisponível para este resgate.")
    if not await select_prize(db, user, claim_id, prize):
        raise GameError("Você já escolheu seu prêmio. Consulte o recibo em Resgatar.")
    if prize == "Timeskip":
        player = await db.player(user)
        player[prize] += 1
        await db.save(user, player)
    else:
        await db.give_loot(user, f"Vale • {prize}")
    await db.record_activity(user, int(time.time()), "apoiador", "Apoiador • teste", "Bônus", prize)
    return replace(claim, prize=prize)


class PrizeView(OwnerView):
    def __init__(self, owner, claim_id):
        super().__init__(owner)
        self.claim_id = claim_id
        for prize in PRIZES:
            button = discord.ui.Button(label=prize, style=discord.ButtonStyle.primary)

            async def choose(interaction, value=prize):
                async with demo_session(interaction) as db:
                    result = await award(db, interaction.user.id, self.claim_id, value)
                await interaction.response.edit_message(embed=receipt(result), view=None)
                self.stop()

            button.callback = choose
            self.add_item(button)


class SupportPanel(GameView):
    def __init__(self):
        super().__init__(timeout=None)

    async def interaction_check(self, interaction):
        return in_demo(interaction.guild_id, interaction.channel_id) and not interaction.user.bot

    @discord.ui.button(
        label="Resgatar",
        emoji="🎁",
        style=discord.ButtonStyle.success,
        custom_id="nv:apoio:resgate",
    )
    async def claim(self, interaction, button):
        async with demo_session(interaction) as db:
            result, repeated = await claim_pack(
                db, interaction.user, interaction.id, int(time.time())
            )
        card = receipt(result, repeated=repeated)
        card.add_field(name="Seu perfil no Discord", value=check_profile(interaction.user))
        if not result.prize and result.roll >= TIERS[result.months].threshold:
            view = PrizeView(interaction.user.id, result.interaction)
            await interaction.response.send_message(embed=card, view=view, ephemeral=True)
        else:
            await interaction.response.send_message(embed=card, ephemeral=True)

    @discord.ui.button(label="Minha fidelidade", emoji="⏳", custom_id="nv:apoio:tempo")
    async def loyalty(self, interaction, button):
        async with demo_session(interaction) as db:
            start = await first_support(db, interaction.user.id)
            claim = await current_claim(db, interaction.user.id)
        months = tier_at(start, int(time.time()))
        state = "Disponível" if not claim else f"Resgatado · dado {claim.roll}/1000"
        text = f"**{label(months)}** · {state}\n"
        if start is None:
            text += "O tempo simulado começa no primeiro resgate."
        else:
            text += f"Em teste desde <t:{start}:d>."
            next_tier = next((m for m in TIERS if m > months), None)
            if next_tier:
                text += f" Próxima faixa <t:{milestone(start, next_tier)}:R>."
        card = embed("⏳ Minha fidelidade", text, GOLD)
        lines = []
        for m, tier in TIERS.items():
            extra = f" · kill {tier.kill}+" if tier.kill else ""
            lines.append(
                f"**{label(m)}** · {tier.rolls} rolls · {tier.extra}K · {tier.threshold}+{extra}"
            )
        card.add_field(name="Pacote por ficha", value="\n".join(lines), inline=False)
        card.add_field(name="Seu perfil no Discord", value=check_profile(interaction.user))
        card.set_footer(text="O tempo de teste continua quando a ficha é reiniciada.")
        await interaction.response.send_message(embed=card, ephemeral=True)

    @discord.ui.button(label="Como apoiar", emoji="📋", custom_id="nv:apoio:regras")
    async def rules(self, interaction, button):
        card = embed(
            "📋 Como ser Apoiador",
            f"Exiba a **tag da Night Vision** e coloque o **convite na bio**. "
            f"A equipe confere a bio. [Regras do programa]({RULES})\n\n"
            "Neste teste, todos podem resgatar. O botão mostra o vínculo real da tag "
            "e simula a aprovação. Nenhum cargo será alterado.\n\n"
            "O dado vale uma vez por ficha. Se atingir a meta, escolha **Reroll de habilidade**, "
            "**Timeskip** ou **Up All**. Clique em **Resgatar** para recuperar o recibo "
            "ou concluir uma escolha pendente.",
            GOLD,
        )
        await interaction.response.send_message(embed=card, ephemeral=True)
