from types import SimpleNamespace as Obj

import pytest
from discord.ext import commands

import config
from cogs.batalhas.combat import take_turn
from cogs.missoes.ficha_teste import ATTRIBUTES, prepare_first_tester
from cogs.missoes.fluxo import finish
from game import DEFAULTS

GUILD = config.NIGHT_VISION_ID
CHANNEL = config.TEST_CHANNEL_ID


@pytest.fixture
def tester(bot, member, monkeypatch):
    member.guild.id = GUILD
    member.roles = []
    monkeypatch.setattr(config, "ALLOWED_GUILD_IDS", {1, GUILD})
    bot._application = Obj(id=1582927189127725159, team=Obj(owner_id=member.id))
    return member


async def test_primeira_ficha_so_no_sandbox_uma_vez(bot, tester, invoke):
    uid = tester.id
    await bot.get_cog("Missoes").cog_load()
    await prepare_first_tester(bot)
    async with bot.db.session(GUILD) as db:
        assert (await db.profile(uid))["nome"] == "Ren da Geada"
        assert await db.player(uid) == DEFAULTS | ATTRIBUTES
        assert (await db.progress(uid))["nivel"] == 20
        assert len(await db.activities(uid)) == 1
    async with bot.db.primary.session(GUILD) as db:
        assert await db.character(uid) is None
    card = (await invoke("!status", channel_id=CHANNEL)).call_args.kwargs["embed"]
    assert "Ren da Geada" in card.description and "Teste livre" in card.description
    assert {f.name: f.value for f in card.fields if f.name in ATTRIBUTES} == {
        k: f"{v}K" for k, v in ATTRIBUTES.items()
    }
    await invoke(f"!resetar {tester.mention}", channel_id=CHANNEL)
    await prepare_first_tester(bot)
    async with bot.db.session(GUILD) as db:
        assert (await db.player(uid))["Vida"] == 0
        assert (await db.progress(uid))["nivel"] == 0
    card = (await invoke(".missao ficha", channel_id=CHANNEL)).call_args.kwargs["embed"]
    assert "Status" in card.title and "450K" in str(card.to_dict())


async def test_ficha_respeita_personagem_e_progresso_anteriores(bot, tester, invoke):
    uid = tester.id
    async with bot.db.session(GUILD) as db:
        profile = {
            "nome": "Outra pessoa",
            "idade": "",
            "genero": "",
            "historia": "História própria",
            "imagem": "",
        }
        await db.save_profile(uid, profile, 0)
        await db.save(uid, DEFAULTS | {"Vida": 150, "Velocidade": 100, "Kills": 3})
        progress = await db.progress(uid) | {"nivel": 7, "concluidas": 33, "tokens": 2}
        await db.save_progress(uid, progress)
    await prepare_first_tester(bot)
    await invoke(".missao ficha", channel_id=CHANNEL)
    async with bot.db.session(GUILD) as db:
        assert await db.profile(uid) == profile | {"revisao": 1}
        assert await db.progress(uid) == progress
        assert await db.player(uid) == DEFAULTS | ATTRIBUTES | {
            "Vida": 150,
            "Velocidade": 100,
            "Kills": 3,
        }
        assert len(await db.activities(uid)) == 1


async def test_ficha_indisponivel_fora_do_canal(bot, tester, invoke):
    bot.application.id = 7
    await prepare_first_tester(bot)
    with pytest.raises(commands.CheckFailure):
        await invoke(".missao ficha", channel_id=8)
    tester.guild.id = 1
    with pytest.raises(commands.CommandInvokeError, match="canal de testes"):
        await invoke(".missao ficha", channel_id=CHANNEL)
    for guild in (1, GUILD):
        async with bot.db.session(guild) as db:
            assert await db.character(tester.id) is None


async def test_primeira_missao_da_ficha(bot, tester, invoke):
    await prepare_first_tester(bot)
    await invoke(".missao kanoe", channel_id=CHANNEL)
    async with bot.db.session(GUILD) as db:
        state = await db.panel("luta", tester.id)
        assert (state["hp"], state["attack"], state["pool"]) == (450, 35, 250)
        for action in ("desviar", "defender", "tecnica", "finalizar"):
            name = "agua6" if action == "tecnica" else None
            take_turn(state, action, tester.id, set(), name, guild_id=GUILD)
        assert state["end"] == "🏆 Missão cumprida"
        await finish(db, tester.id, state)
        assert (await db.progress(tester.id))["concluidas"] == 1
        assert await db.player(tester.id) == DEFAULTS | ATTRIBUTES
