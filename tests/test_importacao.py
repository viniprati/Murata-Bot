import json

import pytest

import config
from game import DEFAULTS, GameError
from scripts.importar_fichas import import_members, parse_member


async def test_previa_importacao_e_conflito(database, monkeypatch):
    monkeypatch.setattr(config, "ALLOWED_GUILD_IDS", frozenset())
    document = json.loads((config.ROOT / "docs/fichas.exemplo.json").read_text())
    guild = int(document["guild_id"])
    uid = int(document["members"][0]["user_id"])
    assert await import_members(database, document) == 1
    async with database.session(guild) as db:
        assert await db.player(uid) == DEFAULTS and await db.skills(uid) == []
    assert await import_members(database, document, apply=True) == 1
    document["members"].insert(0, {"user_id": uid + 1, "Vida": 80})
    with pytest.raises(GameError, match="existe"):
        await import_members(database, document, apply=True)
    async with database.session(guild) as db:
        assert (await db.player(uid))["ProdRoll"] == 0
        assert await db.skills(uid) == [1, 6, 20, 23]
        assert await db.player(uid + 1) == DEFAULTS


@pytest.mark.parametrize(
    "row",
    [{"Vida": "-1"}, {"habslimite": "23"}, {"habsextra": "100"}, {"Foo": False}, {"Cor": "zzz"}],
)
def test_importacao_rejeita_campos_invalidos(row):
    with pytest.raises(GameError):
        parse_member({"user_id": "234567890123456789", **row})
