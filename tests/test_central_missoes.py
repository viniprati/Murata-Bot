from datetime import datetime
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import discord
import pytest
from discord.ext import commands

import config
from cogs.missoes.catalogo import MINIS
from cogs.missoes.contratos import CONTRACTS, SEALS, world_progress
from cogs.missoes.regras import RANKS
from game import DEFAULTS, GameError

GUILD = config.NIGHT_VISION_ID
CHANNEL = config.TEST_CHANNEL_ID


@pytest.fixture
def tester(bot, member, monkeypatch):
    monkeypatch.setattr(config, "ALLOWED_GUILD_IDS", {1, GUILD})
    member.guild.id = GUILD
    member.roles.clear()
    return member


def button(view, label):
    return next(c for c in view.children if getattr(c, "label", None) == label)


def select(view, row):
    return next(c for c in view.children if c.row == row and isinstance(c, discord.ui.Select))


def event(member, channel=CHANNEL):
    return Obj(
        user=member,
        guild_id=member.guild.id,
        channel=Obj(id=channel),
        channel_id=channel,
        message=Obj(id=11),
        response=AsyncMock(),
        data={},
    )


def check_card(card, view):
    assert len(card) <= 6000 and len(card.description) <= 4096
    assert all(len(f.name) <= 256 and len(f.value) <= 1024 for f in card.fields)
    if view:
        rows = view.to_components()
        assert len(rows) <= 5
        for row in rows:
            assert 1 <= len(row["components"]) <= 5
            for component in row["components"]:
                assert len(component.get("label", "")) <= 80
                options = component.get("options", [])
                assert len(options) <= 25
                for option in options:
                    assert len(option["label"]) <= 100 and len(option.get("description", "")) <= 100


async def open_page(invoke, cmd=".missao", channel=CHANNEL):
    result = (await invoke(cmd, channel_id=channel)).call_args.kwargs
    check_card(result["embed"], result["view"])
    return result["embed"], result["view"]


async def click(view, member, label, value=None, *, channel=CHANNEL):
    interaction = event(member, channel)
    assert await view.interaction_check(interaction)
    if value:
        control = select(view, label)
        interaction.data = {"values": [value]}
    else:
        control = button(view, label)
    assert not control.disabled
    await control.callback(interaction)
    interaction.response.edit_message.assert_awaited_once()
    assert view.is_finished()
    result = interaction.response.edit_message.call_args.kwargs
    check_card(result["embed"], result["view"])
    return result["embed"], result["view"]


async def test_prefixo_e_dono_do_painel(bot, tester, invoke):
    for cmd in (".missao", ".MISSÕES", "!missão", "-missoes"):
        card, view = await open_page(invoke, cmd)
        assert "Central de missões" in card.title and len(view.children) == 10
        assert "Pegadas na neve" in card.fields[-1].value
    for cmd in (".resetartudo", ".boss", ".missao123"):
        assert "." not in await bot.get_prefix(Obj(content=cmd))
    with pytest.raises(commands.CheckFailure):
        await invoke(".missao", channel_id=8)
    assert not await view.interaction_check(event(tester, 8))
    other = event(Obj(id=42, guild=tester.guild))
    assert not await view.interaction_check(other)
    assert other.response.send_message.call_args.kwargs["ephemeral"]
    _, closed = await click(view, tester, "Fechar")
    assert closed is None
    with pytest.raises(GameError):
        await click(view, tester, "Fechar")


async def test_catalogo_paginado_detalhes_antes_de_iniciar(bot, tester, invoke, monkeypatch):
    _, home = await open_page(invoke)
    _, view = await click(home, tester, "Procurar missões")
    assert button(view, "Anterior").disabled
    assert len(select(view, 1).options) == 3
    with pytest.raises(GameError):
        await click(view, tester, 1, "inexistente")
    _, view = await click(view, tester, 0, "rank")
    seen = []
    while True:
        options = select(view, 1).options
        seen.extend(opt.value for opt in options)
        if button(view, "Próxima").disabled:
            break
        _, view = await click(view, tester, "Próxima")
    assert sorted(seen) == sorted(RANKS)
    card, detail = await click(view, tester, 1, "mizunoto")
    assert "Pegadas na neve" in card.title and "30K" in str(card.to_dict())
    async with bot.db.session(GUILD) as db:
        assert not await db.panel_message("luta", tester.id)
        assert not await db.activities(tester.id)
    _, view = await click(detail, tester, "Voltar")
    assert view.index == 6 and view.filter == "rank"
    _, detail = await click(view, tester, 1, "mizunoto")
    _, fight = await click(detail, tester, "Aceitar missão")
    assert fight.children[0].item.label == "Atacar"
    card, active = await open_page(invoke, ".missao ativa")
    assert "Pegadas na neve" in card.description and f"{CHANNEL}/11" in card.description
    _, home = await click(active, tester, "Início")
    _, picks = await click(home, tester, "Recomendadas")
    assert not any(c.row == 1 for c in picks.children)
    async with bot.db.primary.session(GUILD) as db:
        assert not await db.panel_message("luta", tester.id)
    monkeypatch.setattr("cogs.batalhas.combat.random.randint", lambda a, b: 1)
    battle = bot.get_cog("Batalhas")
    hit = event(tester)
    await battle.handle(hit, "luta", "atacar", revision=0)
    assert hit.response.edit_message.call_args.kwargs["view"].children[0].item.label == "Decapitar"
    await battle.handle(event(tester), "luta", "finalizar", revision=1)
    card, view = await open_page(invoke, ".missao mundial")
    assert f"1/{SEALS}" in card.fields[0].value
    _, view = await click(view, tester, "Romper selos")
    remaining = []
    while True:
        remaining.extend(o.value for o in select(view, 1).options)
        if button(view, "Próxima").disabled:
            break
        _, view = await click(view, tester, "Próxima")
    assert set(remaining) == (set(RANKS) | set(CONTRACTS)) - {"mizunoto"}


async def test_recomendacoes_cargo_canal_nivel_espera_e_nova_validacao(bot, member, invoke):
    route = RANKS["mizunoto"]
    place = int(route["channel"])
    member.roles.append(Obj(id=int(route["role"])))
    async with bot.db.session(1) as db:
        await db.save(member.id, DEFAULTS | {"Vida": 100, "Velocidade": 100})
    _, view = await open_page(invoke, ".missao recomendadas", channel=8)
    assert [item.value for item in select(view, 1).options] == ["diaria"]
    _, view = await open_page(invoke, ".missao recomendadas", channel=place)
    assert [item.value for item in select(view, 1).options] == ["mizunoto", "diaria"]
    _, view = await click(view, member, 1, "mizunoto", channel=place)
    member.roles.pop()
    with pytest.raises(GameError, match="cargo"):
        await click(view, member, "Aceitar missão", channel=place)
    member.roles.append(Obj(id=int(route["role"])))
    async with bot.db.session(1) as db:
        data = await db.progress(member.id)
        await db.save_progress(member.id, data | {"nivel": 15, "rank_ate": 4000000000})
        await db.bind_mission("semanal", place)
    _, view = await open_page(invoke, "!missao recomendadas", channel=place)
    assert [item.value for item in select(view, 1).options] == ["semanal", "diaria"]
    assert "contratos" not in [o.value for o in select(view, 0).options]
    _, view = await click(view, member, 0, "rank", channel=place)
    card, view = await click(view, member, 1, "mizunoto", channel=place)
    assert button(view, "Aceitar missão").disabled and "4000000000" in str(card.to_dict())


@pytest.mark.parametrize("key", CONTRACTS)
@pytest.mark.parametrize("win", [False, True])
async def test_contratos_decisoes_e_registro_isolado(bot, tester, invoke, key, win):
    story = CONTRACTS[key]
    _, view = await open_page(invoke, ".missao mural")
    _, view = await click(view, tester, story.kind)
    _, view = await click(view, tester, "Aceitar missão")
    for i, scene in enumerate(story.scenes):
        previous = view
        card, view = await click(
            view, tester, scene.right if i == 0 or (i == 1 and win) else scene.wrong
        )
        assert scene.clue in card.fields[0].value
    with pytest.raises(GameError):
        await click(previous, tester, scene.wrong)
    async with bot.db.session(GUILD) as db:
        assert (await db.progress(tester.id))["concluidas"] == 0
        history = await db.activities(tester.id)
        assert len(history) == 1
        assert history[0][1:3] == (story.title, "Vitória" if win else "Falha")
    async with bot.db.primary.session(GUILD) as db:
        assert not await db.activities(tester.id)
    card, view = await click(view, tester, "Chefe mundial")
    assert f"{int(win)}/{SEALS}" in card.fields[0].value
    _, view = await click(view, tester, "Romper selos")
    _, view = await click(view, tester, 0, "contratos")
    assert {o.value for o in select(view, 1).options} == set(CONTRACTS)


async def test_mundial_por_jogador_rota_servidor_e_semana(database):
    monday = int(datetime.fromisoformat("2026-12-21T00:00:00-03:00").timestamp())
    async with database.session(2) as db:
        await db.record_activity(1, monday, "rank", "Outra guilda", "Vitória", "")
    async with database.session(1) as db:
        for uid in (1, 2):
            for offset in (1, 2):
                await db.record_activity(uid, monday + offset, "rank", "Rota", "Vitória", "")
        await db.record_activity(1, monday - 1, "rank", "Ontem", "Vitória", "")
        await db.record_activity(1, monday, "contrato", "Falhou", "Falha", "")
        await db.record_activity(1, monday, "diaria", "Prática", "Vitória", "")
        rows, end = await world_progress(db, monday + 10)
        assert rows == [(1, "rank", "Rota"), (2, "rank", "Rota")]
        assert end == monday + 604800
        for i in range(20):
            await db.record_activity(1, monday + 60, "contrato", str(i), "Vitória", "")
        assert len((await world_progress(db, end - 1))[0]) == SEALS
        assert not (await world_progress(db, end))[0]


async def test_chefes_mini_e_caca_solo(bot, tester, invoke):
    _, view = await open_page(invoke, ".missao bosses")
    card, view = await click(view, tester, "Mini-bosses")
    assert f"{len(MINIS)} no catálogo" in card.description
    assert all(o.value in MINIS for o in select(view, 1).options)
    _, view = await click(view, tester, "Chefes")
    _, view = await click(view, tester, "Bosses")
    card, view = await click(view, tester, "Invocar solo • grátis")
    assert "Escolha do boss" in card.title
    await invoke("!boss escolher 1", channel_id=CHANNEL)
    card, view = await click(view, tester, "Atualizar caça")
    assert "Narração" in str(card.to_dict())
    await invoke("!boss vencer", channel_id=CHANNEL)
    card, view = await click(view, tester, "Voltar")
    assert "1/" in card.fields[-1].value
    card, view = await click(view, tester, "Registro")
    assert "1×" in card.fields[0].value


async def test_invocacao_gratis_antiga_nao_gasta_pergaminho(bot, tester, invoke):
    _, view = await open_page(invoke, ".missao catalogo")
    _, view = await click(view, tester, 0, "boss")
    await invoke("!pergaminho", channel_id=CHANNEL)
    with pytest.raises(GameError, match="saldo mudou"):
        await click(view, tester, "Invocar solo • grátis")
    async with bot.db.session(GUILD) as db:
        assert (await db.progress(tester.id))["pergaminhos"] == 1
        assert not await db.hunt(CHANNEL)


async def test_falha_do_discord_apos_ultimo_clique_nao_repete_registro(bot, tester, invoke):
    story = CONTRACTS["escolta"]
    _, view = await open_page(invoke, ".missao mural")
    _, view = await click(view, tester, story.kind)
    _, view = await click(view, tester, "Aceitar missão")
    for scene in story.scenes[:-1]:
        _, view = await click(view, tester, scene.right)
    last = button(view, story.scenes[-1].right)
    interaction = event(tester)
    interaction.response.edit_message.side_effect = TimeoutError
    with pytest.raises(TimeoutError):
        await last.callback(interaction)
    with pytest.raises(GameError):
        await last.callback(event(tester))
    async with bot.db.session(GUILD) as db:
        assert len(await db.activities(tester.id)) == 1
