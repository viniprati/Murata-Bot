import re
from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord
import pytest
from discord.ext import commands

import config
from database.repositories.habilidades import BROKEN_CURSE
from equipamentos import EQUIPMENT
from game import SKILLS, GameError, normalize
from maestrias import MASTERIES


def interaction(member, key):
    return SimpleNamespace(
        user=member,
        guild_id=member.guild.id,
        channel_id=8,
        data={"custom_id": key},
        response=AsyncMock(),
        followup=AsyncMock(),
    )


async def navigate(view, member, key):
    event = interaction(member, key)
    assert await view.interaction_check(event)
    await next(b for b in view.children if b.custom_id == key).callback(event)
    event.response.edit_message.assert_awaited_once()
    event.response.send_message.assert_not_awaited()
    event.followup.send.assert_not_awaited()
    args = event.response.edit_message.call_args.kwargs
    assert args["view"] is view
    assert [b.custom_id for b in view.children if b.style == discord.ButtonStyle.primary] == [key]
    card = args["embed"]
    assert len(card) <= 6000 and len(card.description) <= 4096
    assert all(len(f.value) <= 1024 for f in card.fields)
    return card


async def test_hablist_menu_com_tres_botoes_e_todos_os_ids(invoke, member):
    send = await invoke("!hablist")
    menu = send.call_args.kwargs
    assert "Central de Habilidades" in menu["embed"].title
    view = menu["view"]
    assert [b.label for b in view.children] == ["Humano", "Oni", "Neutra"]
    assert not any(b.style == discord.ButtonStyle.primary for b in view.children)
    assert "Mundo Transparente" not in menu["embed"].description
    for key in ("humano", "neutra", "oni", "humano"):
        card = await navigate(view, member, key)
        expected = {i for i, s in SKILLS.items() if normalize(s["group"]) == key}
        assert f"**{len(expected)}** habilidades" in menu["embed"].description
        assert {int(n) for n in re.findall(r"`(\d+)`", card.description)} == expected
        common, extra = card.description.split("**Extras")
        assert "**Comuns" in common
        for i in expected:
            assert SKILLS[i]["name"] in (extra if SKILLS[i]["extra"] else common)
        shortcut = await invoke(f"-hablist {key.upper()}")
        assert shortcut.call_args.kwargs["embed"].to_dict() == card.to_dict()
        assert len(shortcut.call_args.kwargs["view"].children) == 3
    send.assert_awaited_once()
    with pytest.raises(commands.CommandInvokeError, match="hablist humano"):
        await invoke("!hablist desconhecida")


async def test_vagas_atualizam_sem_trocar_de_categoria(bot, member, invoke):
    sent = await invoke("!hablist oni")
    view = sent.call_args.kwargs["view"]
    initial = sent.call_args.kwargs["embed"].description
    assert "🟢 `09`" in initial and "♾️ `27`" in initial
    assert "Oni comum **0/3** · Quebra **0/3**" in initial
    async with bot.db.session(1) as db:
        for uid in (10, 11, 12):
            await db.change_skill(uid, 9, roles={config.ONI})
        for uid in (13, 14):
            await db.change_skill(uid, 9, roles={config.ONI, BROKEN_CURSE})
        await db.set_limit(27, 0)
    async with bot.db.session(2) as db:
        await db.change_skill(16, 9, roles={config.ONI, BROKEN_CURSE})
    card = await navigate(view, member, "oni")
    assert "🟡 `09`" in card.description and "5/6" in card.description
    assert "Oni comum **3/3** · Quebra **2/3**" in card.description
    assert "🔴 `27`" in card.description and "0/0" in card.description
    async with bot.db.session(1) as db:
        await db.change_skill(15, 9, roles={config.ONI, BROKEN_CURSE})
        await db.set_limit(9, 8)
    card = await navigate(view, member, "oni")
    assert "🔴 `09`" in card.description and "6/8" in card.description
    async with bot.db.session(1) as db:
        await db.change_skill(15, 9, remove=True)
        await db.set_limit(9, 5)
    assert "🔴 `09`" in (await navigate(view, member, "oni")).description
    sent.assert_awaited_once()


async def test_cota_neutra_preserva_titulares_sem_classificacao(bot, member, invoke):
    async with bot.db.session(1) as db:
        await db.change_skill(10, 8, roles={config.HUMAN})
        await db.change_skill(11, 8, roles={config.ONI})
        await db.change_skill(12, 8)
    card = (await invoke("!hablist neutra")).call_args.kwargs["embed"]
    assert "3/14" in card.description
    assert "Humanos **1/7** · Onis **1/7** · Sem grupo **1**" in card.description


@pytest.mark.parametrize("command", ["!hablist", "!equipamentos", "!maestrias"])
async def test_catalogos_so_podem_ser_alterados_por_quem_abriu(invoke, member, command):
    view = (await invoke(command)).call_args.kwargs["view"]
    event = interaction(member, view.children[0].custom_id)
    event.user = SimpleNamespace(id=45)
    assert not await view.interaction_check(event)
    assert event.response.send_message.call_args.kwargs["ephemeral"]
    event.response.edit_message.assert_not_awaited()
    event.user = member
    event.guild_id = 2
    with pytest.raises(GameError):
        await view.children[0].callback(event)
    event.response.edit_message.assert_not_awaited()


async def test_maestrias_filtram_e_atualizam_o_personagem_consultado(bot, invoke, member):
    other = SimpleNamespace(id=98441, display_name="Outro", guild=member.guild, bot=False)
    sent = await invoke(f"!maestrias {member.mention}", author=other)
    view = sent.call_args.kwargs["view"]
    assert "ainda não" in (await navigate(view, other, "progresso")).description
    async with bot.db.session(1) as db:
        await db.set_mastery(member.id, "agua", 3)
        await db.set_mastery(other.id, "akaza", 1)
    for key, label in (("cacadores", "Caçadores"), ("onis", "Onis")):
        page = await navigate(view, other, key)
        assert len(page.fields) == 1 and page.fields[0].name == label
        for code, school in MASTERIES.items():
            assert (f"`{code}`" in page.fields[0].value) == (school["group"] == label)
    page = await navigate(view, other, "progresso")
    assert len(page.fields) == 1 and "Água · **3/7**" in page.fields[0].value
    assert member.display_name in page.title
    sent.assert_awaited_once()
    assert (await invoke("!maestria")).call_args.kwargs["view"]


async def test_equipamentos_mostram_posse_e_destaque_atuais(bot, invoke, member):
    sent = await invoke("!equipamentos")
    view = sent.call_args.kwargs["view"]
    assert all(
        item["name"] in sent.call_args.kwargs["embed"].description for item in EQUIPMENT.values()
    )
    assert "ainda não possui" in (await navigate(view, member, "meus")).description
    async with bot.db.session(1) as db:
        await db.change_equipment(member.id, "obanai", set())
    member.roles.append(SimpleNamespace(id=1162054441365667950))
    page = await navigate(view, member, "meus")
    assert "Espada de Obanai" in page.description and "Leque de Douma" in page.description
    await invoke("!equipar obanai")
    page = await navigate(view, member, "equipado")
    assert "Espada de Obanai" in page.description and "Leque" not in page.description
    await invoke("!desequipar")
    page = await navigate(view, member, "equipado")
    assert "Nenhum item equipado" in page.description
    sent.assert_awaited_once()
