import asyncio

import pytest

import config
from game import (
    DEFAULTS,
    INITIAL,
    GameError,
    adjust,
    apply_vip,
    field_name,
    image_url,
    main_stats,
    reset_player,
    skill_id,
    use_item,
)


@pytest.mark.parametrize(
    "url",
    [
        "https://example.org:abc/a",
        "https://example.org:70000/a",
        "https://:secret@example.org/a",
        "https://.bad..host/a",
        "https://example.org/a<b",
    ],
)
def test_imagem_rejeita_endereco_invalido(url):
    with pytest.raises(GameError, match="link direto"):
        image_url(url)


def test_ajustes():
    p = DEFAULTS.copy()
    adjust(p, main_stats({config.ONI}), "140")
    adjust(p, main_stats({config.HYBRID}), "+ 10")
    adjust(p, ["Energia"], "-20")
    assert (p["Vida"], p["Velocidade"], p["Energia"], p["Fôlego"]) == (150, 150, 120, 10)
    for arg in ("+", "- 200", "3.5", "--1", "1 3", "-5 2"):
        with pytest.raises(GameError):
            adjust(p, ["Vida", "Velocidade"], arg)
    assert p["Vida"] == 150
    assert field_name("fAmíLiA_OnI", INITIAL) == "FamOniRoll"


def test_vip_e_reset():
    p = DEFAULTS | {"Vida": 83, "Timeskip": 1, "Apa": "imagem"}
    apply_vip(p, "akaza")
    assert p["ProdRoll"] == 5 and p["StatusExtra"] == 120
    apply_vip(p, "akaza", remove=True)
    assert p["ProdRoll"] == 2
    reset_player(p, {config.VIP_ROLES["rui"], config.VIP_ROLES["murata"]})
    assert (p["KekkiRoll"], p["RespRoll"], p["FamOniRoll"], p["StatusExtra"]) == (6, 6, 9, 100)
    assert (p["Vida"], p["Timeskip"], p["Apa"]) == (0, 0, "imagem")


def test_teto_de_progressao():
    p = DEFAULTS | {"StatusExtra": 50, "Vida": 248}
    used, _ = use_item(p, {config.HUMAN}, "StatusExtra", 30)
    assert used == 2 and p["Fôlego"] == 2 and p["StatusExtra"] == 48
    with pytest.raises(GameError):
        use_item(p, {config.HUMAN}, "StatusExtra", 30)
    oni = {config.ONI, 1014639660158423080}
    p.update(Vida=400)
    with pytest.raises(GameError):
        use_item(p, oni, "StatusExtra", 1)
    use_item(p, oni | {1115071659863461949}, "StatusExtra", 10)
    assert p["Energia"] == 10 and p["Vida"] == 410


async def test_transferencia_concorrente_e_isolamento(database):
    results = await asyncio.gather(
        *(database.donate(1, 10, 20, "FamRoll", "2") for _ in range(2)), return_exceptions=True
    )
    assert results.count(2) == 1 and any(isinstance(r, GameError) for r in results)
    for quantity in ("0", "-1", "1.2", "2"):
        with pytest.raises(GameError):
            await database.donate(1, 10, 20, "FamRoll", quantity)
    with pytest.raises(GameError):
        await database.donate(1, 10, 10, "FamRoll", "all")
    assert await database.donate(1, 10, 20, "FamRoll", "all") == 1
    async with database.session(1) as db:
        assert (await db.player(10))["FamRoll"] == 0
        assert (await db.player(20))["FamRoll"] == 6
    async with database.session(2) as db:
        assert (await db.player(20)) == DEFAULTS


async def test_habilidades_e_limites(database):
    assert skill_id("constituição") == 1 and skill_id("Colisão") == 19
    assert skill_id("mundo transparente") == 6 and skill_id("10") == 10
    with pytest.raises(GameError):
        skill_id("fisiol")
    async with database.session(1) as db:
        for i in (1, 2, 3, 14, 30):
            await db.change_skill(10, i)
        with pytest.raises(GameError, match="slots"):
            await db.change_skill(10, 4)
        with pytest.raises(GameError, match="já tem"):
            await db.change_skill(10, 1)
        with pytest.raises(GameError, match="Limite"):
            await db.change_skill(20, 30)
        with pytest.raises(GameError):
            await db.set_limit(1, 0)
        await db.change_skill(10, 30, remove=True)
        assert await db.change_skill(20, 30) == (1, 1)
        await db.set_limit(30, 2)
        await db.change_skill(10, 30)
        with pytest.raises(GameError):
            await db.reset_limits()
        assert len(await db.skill_owners(1)) == 2
        assert not await db.skill_owners(2)


async def test_persistencia_e_reset(database):
    async with database.session(1) as db:
        await db.save(1, DEFAULTS | {"Pontos": 24, "Apa": "url"})
        await db.save(2, DEFAULTS | {"Pontos": 35})
        await db.change_skill(1, 1)
        await db.save_panel("luta", 1, 5, {"turn": 1})
    await database.close()
    await database.open()
    async with database.session(1) as db:
        assert await db.ranking() == [(2, 35), (1, 24)]
        assert (await db.panel("luta", 1, 5))["turn"] == 1
        with pytest.raises(GameError):
            await db.panel("luta", 2, 5)
        assert await db.reset_all() == 2
        assert await db.player(1) == DEFAULTS | {"Apa": "url"}
        assert await db.skills(1) == [1]
        assert await db.panel("luta", 1) is None
        assert not await db.ranking()
