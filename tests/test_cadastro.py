from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from discord.ext import commands

import config
from equipamentos import SOUND_HASHIRA, styles
from game import GameError

LEQUE = 1162054441365667950
FOICES = 1169778650732822530


def click(member, key=None):
    return SimpleNamespace(
        user=member,
        guild_id=member.guild.id,
        channel_id=8,
        response=AsyncMock(),
        followup=AsyncMock(),
        data={"custom_id": key},
    )


async def form_for(invoke, member, command="!criarficha"):
    view = (await invoke(command)).call_args.kwargs["view"]
    other = click(member)
    other.user = SimpleNamespace(id=0)
    assert not await view.interaction_check(other)
    interaction = click(member)
    await view.children[0].callback(interaction)
    form = interaction.response.send_modal.call_args.args[0]
    assert len(form.to_dict()["components"]) == 5
    return form


async def preview(form, member, name):
    form.inputs["nome"]._value = name
    interaction = click(member)
    await form.on_submit(interaction)
    args = interaction.response.send_message.call_args.kwargs
    assert args["ephemeral"]
    return args["view"]


async def test_cadastro_preserva_ficha_e_recusa_formularios_antigos(bot, invoke, member):
    async with bot.db.session(1) as db:
        await db.save(member.id, {"Vida": 560, "ProdRoll": 0, "SlotFam": 3})
        await db.change_skill(member.id, 6)
        before = await db.player(member.id)
    form = await form_for(invoke, member)
    form.inputs["imagem"]._value = "javascript:1"
    with pytest.raises(GameError, match="HTTP"):
        await preview(form, member, "Ara")
    form.inputs["imagem"]._value = "https://example.org/arte.gif"
    form.inputs["historia"]._value = "Nasceu na montanha."
    panel = await preview(form, member, "Ara")
    stale = await preview(form, member, "Outra")
    async with bot.db.session(1) as db:
        assert await db.profile(member.id) is None
    await panel.children[0].callback(click(member))
    with pytest.raises(GameError, match="mudou"):
        await stale.children[0].callback(click(member))
    with pytest.raises(commands.CommandInvokeError, match="já tem"):
        await invoke("!criarficha")
    embed = (await invoke("!status")).call_args.kwargs["embed"]
    assert "Ara" in embed.description and embed.image.url.endswith("arte.gif")
    assert any(f.value == "Nasceu na montanha." for f in embed.fields)
    edit = await form_for(invoke, member, "!editarficha")
    assert edit.inputs["nome"].default == "Ara"
    edit_panel = await preview(edit, member, "Aya")
    await edit_panel.children[0].callback(click(member))
    async with bot.db.session(1) as db:
        assert (await db.profile(member.id))["nome"] == "Aya"
        assert await db.player(member.id) == before and await db.skills(member.id) == [6]
    async with bot.db.session(2) as db:
        assert await db.profile(member.id) is None


async def test_cancelar_cadastro_e_nome_em_branco(bot, invoke, member):
    form = await form_for(invoke, member)
    with pytest.raises(GameError, match="nome"):
        await preview(form, member, " ")
    view = await preview(form, member, "Uma ficha")
    await view.children[1].callback(click(member))
    with pytest.raises(GameError):
        await view.children[0].callback(click(member))
    async with bot.db.session(1) as db:
        assert await db.character(member.id) is None


async def test_status_usa_uma_mensagem_para_todas_as_abas(invoke, member):
    sent = await invoke("!status")
    view = sent.call_args.kwargs["view"]
    assert {b.custom_id for b in view.children} == {"itens", "status", "habilidades"}
    for key in ("habilidades", "itens", "status") * 5:
        event = click(member, key)
        await next(btn for btn in view.children if btn.custom_id == key).callback(event)
        event.response.edit_message.assert_awaited_once()
        assert event.response.edit_message.call_args.kwargs["view"] is view
        assert key in event.response.edit_message.call_args.kwargs["embed"].title.lower()
        event.response.send_message.assert_not_awaited()
        event.followup.send.assert_not_awaited()
    sent.assert_awaited_once()


async def test_itens_registro_e_destaque_apenas_do_inventario(invoke, member, bot):
    target = member.mention
    with pytest.raises(commands.MissingPermissions):
        await invoke(f"!setitem {target} obanai")
    with pytest.raises(commands.CommandInvokeError, match="possui"):
        await invoke("!equipar obanai")
    member.guild_permissions.manage_nicknames = True
    await invoke(f"!setitem {target} Espada do Obanai")
    await invoke(f"!setitem {target} mitsuri")
    await invoke("!equipar mitsuri")
    await invoke("!equipar obanai")
    status = (await invoke("!status")).call_args.kwargs["embed"]
    assert any("Espada de Obanai · equipado" in f.value for f in status.fields)
    async with bot.db.session(1) as db:
        assert await db.equipment(member.id) == {"obanai": 1, "mitsuri": 0}
    await invoke("!desequipar")
    await invoke(f"!removeitem {target} mitsuri")
    async with bot.db.session(1) as db:
        assert await db.equipment(member.id) == {"obanai": 0}
    async with bot.db.session(2) as db:
        assert await db.equipment(member.id) == {}


async def test_troca_de_estilo_mantem_armas_e_uso_mas_nao_cargo(invoke, member, bot):
    member.roles = [SimpleNamespace(id=r) for r in (config.ONI, LEQUE, 1289966644311101471)]
    await invoke("!itens")
    await invoke("!equipar leque")
    member.roles = [SimpleNamespace(id=r) for r in (config.ONI, FOICES)]
    embed = (await invoke("!status")).call_args.kwargs["embed"]
    fields = {f.name: f.value for f in embed.fields}
    assert fields["Estilo de luta"] == "Foices"
    assert "Leque de Douma" in fields["Equipamentos"] and "Foices" in fields["Equipamentos"]
    await invoke("-leque1")
    async with bot.db.session(1) as db:
        assert await db.equipment(member.id) == {"foices": 0, "leque": 1}
    member.roles = [SimpleNamespace(id=config.HUMAN)]
    with pytest.raises(commands.CommandInvokeError):
        await invoke("-leque1")
    assert "⚠" in styles({LEQUE, FOICES})
    assert "⚠" not in styles({LEQUE, FOICES, SOUND_HASHIRA})
