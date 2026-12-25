import re
from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord
import pytest

import config
from cogs.ajuda.guias import PUBLIC, guides
from cogs.ajuda.views import lookup
from cogs.missoes.regras import NARRATOR
from game import GameError


def interaction(member, *values):
    return SimpleNamespace(
        user=member,
        guild_id=member.guild.id,
        channel_id=8,
        data={"values": list(values)},
        response=AsyncMock(),
        followup=AsyncMock(),
    )


def button(view, label):
    return next(child for child in view.children if getattr(child, "label", None) == label)


def menu(view):
    return next(child for child in view.children if isinstance(child, discord.ui.Select))


async def go(view, member, label, expected):
    event = interaction(member, expected)
    assert await view.interaction_check(event)
    control = button(view, label) if label else menu(view)
    await control.callback(event)
    event.response.edit_message.assert_awaited_once()
    event.response.send_message.assert_not_awaited()
    event.followup.send.assert_not_awaited()
    args = event.response.edit_message.call_args.kwargs
    assert args["view"] is view
    assert [o.value for o in menu(view).options if o.default] == [expected]
    return args["embed"]


async def test_menu_atualiza_uma_mensagem_e_respeita_prefixo(invoke, member):
    sent = await invoke("-help")
    args = sent.call_args.kwargs
    view = args["view"]
    assert "Primeiros passos" in args["embed"].title
    assert "`-criarficha`" in args["embed"].fields[0].value
    assert [o.value for o in menu(view).options] == list(PUBLIC)
    assert len(view.to_components()) == 2
    page = await go(view, member, "Ficha", "ficha")
    assert "`-editarficha`" in page.fields[0].value
    await go(view, member, "Próximo", "rolls")
    await go(view, member, "Anterior", "ficha")
    await go(view, member, "Início", "inicio")
    assert "Combate" in (await go(view, member, "Combate", "combate")).title
    await go(view, member, None, "bosses")
    assert button(view, "Próximo").disabled
    await go(view, member, "Início", "inicio")
    assert "Missões" in (await go(view, member, "Missões", "missoes")).title
    sent.assert_awaited_once()


@pytest.mark.parametrize(
    "query,topic",
    [
        ("!ajuda habilidades", "habilidades"),
        ("!help rolls", "rolls"),
        ("-murata -st", "ficha"),
        ("!ajuda -itens", "inventario"),
        ("!ajuda missões", "missoes"),
        ("!ajuda missão semanal", "missoes"),
        ("!ajuda marca agua", "tecnicas"),
        ("!ajuda marca", "rolls"),
        ("!ajuda !treino-pesado", "treinos"),
        ("!ajuda equipar obanai", "equipamentos"),
        ("!ajuda -lenda agua", "maestrias"),
        ("!ajuda -ranking", "ficha"),
        ("!ajuda doar", "inventario"),
        ("!ajuda boss", "bosses"),
    ],
)
async def test_atalhos(invoke, query, topic):
    card = (await invoke(query)).call_args.kwargs["embed"]
    assert PUBLIC[topic].title in card.title
    assert "Não encontrei" not in card.description


async def test_modal_consulta_tecnica_sem_executar(invoke, member, bot):
    sent = await invoke("!ajuda")
    view = sent.call_args.kwargs["view"]
    event = interaction(member)
    await button(view, "Buscar").callback(event)
    modal = event.response.send_modal.call_args.args[0]
    modal.topic._value = "-akaza1"
    submit = interaction(member)
    await modal.on_submit(submit)
    page = submit.response.edit_message.call_args.kwargs["embed"]
    assert "`!guia akaza`" in page.description
    assert "Técnicas" in page.title
    async with bot.db.session(member.guild.id) as db:
        assert not await db.character(member.id)
    sent.assert_awaited_once()


async def test_consulta_desconhecida_e_restrita(invoke, member):
    args = (await invoke("!ajuda setar")).call_args.kwargs
    assert "Não encontrei" in args["embed"].description
    view = args["view"]
    event = interaction(member)
    await button(view, "Buscar").callback(event)
    modal = event.response.send_modal.call_args.args[0]
    modal.topic._value = "nada disso existe"
    submit = interaction(member)
    await modal.on_submit(submit)
    assert submit.response.send_message.call_args.kwargs["ephemeral"]
    submit.response.edit_message.assert_not_awaited()


async def test_permissoes_reavaliadas_ao_navegar(invoke, member, bot):
    member.guild_permissions.manage_nicknames = True
    member.guild_permissions.manage_messages = True
    view = (await invoke("!ajuda equipe")).call_args.kwargs["view"]
    assert {"equipe", "registros", "gestao"} <= {o.value for o in menu(view).options}
    assert lookup(bot, guides(member), "vagas") == "gestao"
    assert lookup(bot, guides(member), "resetar") is None
    member.guild_permissions.manage_messages = False
    member.guild_permissions.manage_nicknames = False
    member.roles.append(SimpleNamespace(id=NARRATOR))
    old = interaction(member, "registros")
    await menu(view).callback(old)
    assert "Primeiros passos" in old.response.edit_message.call_args.kwargs["embed"].title
    assert {o.value for o in menu(view).options} == {*PUBLIC, "narracao"}
    assert lookup(bot, guides(member), "boss invocar") == "narracao"
    card = await go(view, member, None, "narracao")
    assert "!boss invocar" in card.fields[0].value
    member.roles.clear()
    member.guild_permissions.manage_guild = True
    result = await go(view, member, None, "gestao")
    assert [field.name for field in result.fields] == ["Canais"]


async def test_isolamento_e_expiracao(invoke, member):
    view = (await invoke("!ajuda")).call_args.kwargs["view"]
    other = interaction(member)
    other.user = SimpleNamespace(id=999)
    assert not await view.interaction_check(other)
    assert other.response.send_message.call_args.kwargs["ephemeral"]
    event = interaction(member, "ficha")
    event.guild_id = 2
    with pytest.raises(GameError):
        await menu(view).callback(event)
    event.response.edit_message.assert_not_awaited()
    view.message = AsyncMock()
    view.stop()
    await view.on_timeout()
    view.message.edit.assert_awaited_once_with(view=None)
    with pytest.raises(GameError):
        await button(view, "Ficha").callback(interaction(member))


async def test_todos_os_exemplos_e_limites_do_discord(bot, member, invoke):
    view = (await invoke("!ajuda")).call_args.kwargs["view"]
    member.guild.id = config.TEST_GUILD_ID
    pages = guides(member)
    for key in pages:
        card = view.render(pages, key)
        assert len(card) < 1200 and len(card.fields) <= 7
        assert len(menu(view).options) <= 25
        assert all(len(o.label) <= 100 and len(o.description) <= 100 for o in menu(view).options)
        assert all(len(f.value) < 1024 for f in card.fields)
        for cmd in re.findall(r"`!([^\s`]+)", str(card.to_dict())):
            assert bot.get_command(cmd), cmd
    assert not [cmd for cmd in bot.all_commands if not lookup(bot, pages, cmd)]
