import asyncio
from datetime import datetime
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import pytest

import config
from cogs.ficha import apoiador as support
from database.apoiador import current_claim, first_support
from game import BASIC_ROLLS, DEFAULTS, GameError

GUILD = config.NIGHT_VISION_ID
CHANNEL = config.TEST_CHANNEL_ID


@pytest.fixture(autouse=True)
def night_vision(monkeypatch, bot, member):
    monkeypatch.setattr(config, "ALLOWED_GUILD_IDS", {GUILD})
    member.guild.id = GUILD
    member.roles = []
    member.primary_guild = Obj(id=GUILD, identity_enabled=None)


def click(bot, member, interaction_id=123):
    return Obj(
        client=bot,
        guild_id=GUILD,
        channel_id=CHANNEL,
        user=member,
        id=interaction_id,
        response=AsyncMock(),
    )


def control(view, label):
    return next(item for item in view.children if item.label == label)


def test_perfil_diferencia_tag_ativa_vinculo_e_falta_de_dados(member):
    assert "indefinida" in support.check_profile(member)
    member.primary_guild.identity_enabled = True
    member.roles = [Obj(id=support.SUPPORTER)]
    assert "Night Vision visível" in support.check_profile(member)
    assert "presente" in support.check_profile(member)
    member.primary_guild.identity_enabled = False
    assert "oculta" in support.check_profile(member)
    member.primary_guild.id = 8
    assert "outro servidor" in support.check_profile(member)
    member.primary_guild = None
    assert "sem vínculo" in support.check_profile(member)


async def test_painel_persistente_privado_e_restrito(bot, member, invoke, monkeypatch):
    args = (await invoke("!apoiador", channel_id=CHANNEL)).call_args.kwargs
    assert "teste" in args["embed"].footer.text.lower()
    view = args["view"]
    assert view.is_persistent()
    assert len(view.children) == 3
    assert any(v.to_components() == view.to_components() for v in bot.persistent_views)
    for label in ["Minha fidelidade", "Como apoiar"]:
        event = click(bot, member)
        assert await view.interaction_check(event)
        await control(view, label).callback(event)
        reply = event.response.send_message.call_args.kwargs
        assert reply["ephemeral"] and len(reply["embed"]) < 1400
    async with bot.db.sandbox.session(GUILD) as db:
        assert await db.character(member.id) is None
    for guild, channel in [(GUILD, 8), (config.TEST_GUILD_ID, CHANNEL), (None, CHANNEL)]:
        event = click(bot, member)
        event.guild_id, event.channel_id = guild, channel
        assert not await view.interaction_check(event)
        with pytest.raises(GameError):
            await control(view, "Resgatar").callback(event)
    monkeypatch.setattr(config, "EXCLUSIVE_CHANNELS", {})
    assert not await view.interaction_check(click(bot, member))
    with pytest.raises(GameError):
        await control(view, "Resgatar").callback(click(bot, member))


async def test_resgates_simultaneos_e_reinicio(bot, member, monkeypatch):
    calls = []

    def draw(low, high):
        calls.append((low, high))
        return 699

    monkeypatch.setattr(support.random, "randint", draw)
    async with bot.db.session(GUILD) as db:
        await db.save(member.id, {"Vida": 610})
    events = [click(bot, member, i) for i in (10, 11)]
    button = control(support.SupportPanel(), "Resgatar")
    await asyncio.gather(*(button.callback(i) for i in events))
    replies = [i.response.send_message.call_args.kwargs for i in events]
    assert all(r["ephemeral"] and "view" not in r for r in replies)
    assert sum("já resgatou" in r["embed"].title for r in replies) == 1
    await bot.db.close()
    await bot.db.open()
    await bot.reload_extension("cogs.ficha")
    view = next(
        v
        for v in bot.persistent_views
        if v.to_components() == support.SupportPanel().to_components()
    )
    repeat = click(bot, member, 12)
    await control(view, "Resgatar").callback(repeat)
    assert "699" in repeat.response.send_message.call_args.kwargs["embed"].description
    assert calls == [(1, 1000)]
    async with bot.db.sandbox.session(GUILD) as db:
        player = await db.player(member.id)
        assert player["Vida"] == 610 and player["Fôlego"] == player["Velocidade"] == 250
        assert player["StatusExtra"] == 200 and player["Energia"] == 0
        assert all(player[k] == DEFAULTS[k] + 5 for k in BASIC_ROLLS)
        assert player["MarcaRoll"] == DEFAULTS["MarcaRoll"]
        assert len(await db.activities(member.id)) == 1
    async with bot.db.primary.session(GUILD) as db:
        assert await db.character(member.id) is None
        assert not await db.one("SELECT 1 FROM sqlite_master WHERE name='resgates_apoiador'")
    member.add_roles.assert_not_called()
    member.remove_roles.assert_not_called()


async def test_discord_encaminha_cliques_do_painel_ja_publicado(bot, member):
    # Um painel enviado por outra sessão do mesmo bot não está no cache local.
    for key in ("tempo", "regras", "resgate"):
        event = click(bot, member)
        event.message = Obj(id=81234)
        event.data = {"custom_id": f"nv:apoio:{key}", "component_type": 2}
        answered = asyncio.Event()
        event.response.send_message.side_effect = lambda done=answered, **kwargs: done.set()
        bot._connection._view_store.dispatch_view(2, event.data["custom_id"], event)
        await asyncio.wait_for(answered.wait(), timeout=2)
        assert event.response.send_message.call_args.kwargs["ephemeral"]


@pytest.mark.parametrize("prize", support.PRIZES)
async def test_escolha_unica_mesmo_reabrindo_recibo(bot, member, monkeypatch, prize):
    monkeypatch.setattr(support.random, "randint", lambda a, b: 700)
    button = control(support.SupportPanel(), "Resgatar")
    events = [click(bot, member, i) for i in (1, 2)]
    for event in events:
        await button.callback(event)
    choices = [i.response.send_message.call_args.kwargs["view"] for i in events]
    other = click(bot, Obj(id=200, bot=False))
    assert not await choices[0].interaction_check(other)
    winner = click(bot, member, 3)
    await control(choices[1], prize).callback(winner)
    assert winner.response.edit_message.call_args.kwargs["view"] is None
    with pytest.raises(GameError, match="já escolheu"):
        await control(choices[0], "Timeskip").callback(click(bot, member, 4))
    async with bot.db.session(GUILD) as db:
        claim = await current_claim(db, member.id)
        assert claim.prize == prize
        assert (await db.player(member.id))["Timeskip"] == int(prize == "Timeskip")
        assert await db.loot(member.id) == ([] if prize == "Timeskip" else [(f"Vale • {prize}", 1)])


async def test_reset_renova_ficha_preserva_fidelidade_e_recusa_botao_antigo(
    bot, member, invoke, monkeypatch
):
    monkeypatch.setattr(support.random, "randint", lambda a, b: 900)
    start = int(datetime(2026, 1, 31, 10, tzinfo=support.BRASILIA).timestamp())
    assert support.tier_at(start, support.milestone(start, 1) - 1) == 0
    assert (
        support.tier_at(start, int(datetime(2026, 2, 28, 10, tzinfo=support.BRASILIA).timestamp()))
        == 1
    )
    member.roles = [Obj(id=config.ONI)]
    for i, (month, cap, extra, kills) in enumerate(
        [(0, 300, 200, 0), (3, 375, 350, 1), (6, 450, 400, 1)]
    ):
        if i:
            command = f"!resetar {member.mention}" if i == 1 else f"!resetartudo {GUILD}"
            await invoke(command, channel_id=CHANNEL)
        async with bot.db.session(GUILD, actor=member.id) as db:
            assert not await current_claim(db, member.id)
            await support.claim_pack(db, member, i + 1, support.milestone(start, month))
            assert await first_support(db, member.id) == start
            assert (await current_claim(db, member.id)).months == month
            player = await db.player(member.id)
            assert player["Energia"] == player["Vida"] == cap
            assert player["Fôlego"] == 0 and player["Kills"] == kills
            assert player["StatusExtra"] == extra
            if i:
                with pytest.raises(GameError, match="reiniciada"):
                    await support.award(db, member.id, 1, "Timeskip")
