import re

import discord

from cogs.tecnicas.catalog import BREATHS, CATEGORIES, GUIDES, TECHNIQUES
from utils import card


async def test_indices_de_tecnicas_e_guias(invoke):
    for command in ("!tecnicas", "-guia"):
        result = (await invoke(command)).call_args.kwargs["embed"]
        assert len(result.description) <= 4096 and len(result) <= 6000
        for style, category in BREATHS.items():
            row = f"{GUIDES[style]['emoji']}  `{command} {style}`  ·  {len(CATEGORIES[category])} técnicas"
            assert row in result.description.splitlines()
        other = (
            set(GUIDES) - BREATHS.keys()
            if command == "-guia"
            else set(CATEGORIES) - set(BREATHS.values())
        )
        assert {key for field in result.fields for key in field.value.split(" · ")} == other


async def test_moldes_das_respiracoes(invoke):
    icons = set()
    for style, category in BREATHS.items():
        data = GUIDES[style]
        emoji = discord.PartialEmoji.from_str(data["emoji"])
        guide = (await invoke(f"-guia {style}")).call_args.kwargs["embed"]
        summary = (await invoke(f"!tecnicas {style}")).call_args.kwargs["embed"]
        assert data["emoji"] in summary.description
        assert guide.image.url == data["image"]
        assert guide.color == summary.color
        assert data["title"] in guide.title
        assert emoji.name == f"respiracao_{style.replace('-', '_')}" and emoji.id
        assert guide.thumbnail.url == str(emoji.url)
        icons.add(emoji.id)
        commands = set(re.findall(r"`-([\w-]+)`", guide.description))
        assert set(CATEGORIES[category]) <= commands <= TECHNIQUES.keys()
        assert all(f"`!{name}`" in summary.description for name in CATEGORIES[category])
    assert len(icons) == len(BREATHS) == 15


async def test_variantes_e_artes_demoniacas(invoke, member):
    for first, second in [
        ("!tecnicas chama", "!técnicas chamas"),
        ("-guia chama", "-guia-chamas"),
        ("-guia trovão negro", "-guia-trovao-negro"),
        ("!guias ÁGUA", "!guia-agua"),
    ]:
        a = (await invoke(first)).call_args.kwargs["embed"]
        b = (await invoke(second)).call_args.kwargs["embed"]
        assert a.to_dict() == b.to_dict()
    result = (await invoke("-guia akaza")).call_args.kwargs["embed"]
    assert result.to_dict() == card(GUIDES["akaza"], member).to_dict()


async def test_consulta_das_respiracoes_sem_efeitos_publicados(invoke, member):
    from types import SimpleNamespace

    for key, role, last in [
        ("nevoa-negra", 1542320487781236817, 7),
        ("chama-negra", 1542320541476593674, 9),
    ]:
        member.roles.append(SimpleNamespace(id=role))
        card = (await invoke(f"!guia {key}")).call_args.kwargs["embed"]
        assert f"<@&{role}>" in card.description and f"!{key}{last}" in card.description
        assert "ainda não executa" in card.description
        status = (await invoke("!status")).call_args.kwargs["embed"]
        assert any(key.replace("-", " ").title() in f.value for f in status.fields)
