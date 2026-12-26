"""Ficha inicial para experimentar os dois lados das missões no canal de testes."""

import time

import config
from game import GameError

ATTRIBUTES = {"Vida": 450, "Velocidade": 35, "Fôlego": 250, "Energia": 250}
PROFILE = {
    "nome": "Ren da Geada",
    "idade": "",
    "genero": "",
    "historia": "Uma trilha de pegadas cruza a neve. Ren segue os rastros até o velho posto de vigia.",
    "imagem": "",
}


async def prepare_sheet(bot, user, *, initial=False):
    """Completa apenas os campos vazios, sem reescrever a ficha após um reset."""
    if not config.has_test_channel(config.NIGHT_VISION_ID):
        raise GameError("A ficha de treino só está disponível no canal de testes da Night Vision.")
    async with bot.db.sandbox.session(config.NIGHT_VISION_ID, command="missao ficha") as db:
        # O histórico permanece após os resets. A criação automática só ocorre uma vez.
        if initial and await db.one(
            """SELECT 1 FROM historico_missoes h JOIN personagens p ON p.id=h.personagem_id
               WHERE p.servidor_id=? AND h.categoria='ficha_inicial' LIMIT 1""",
            db.id,
        ):
            return
        if not await db.profile(user):
            await db.save_profile(user, PROFILE, 0)
        player = await db.player(user)
        missing = {k: v for k, v in ATTRIBUTES.items() if not player[k]}
        if missing:
            await db.save(user, player | missing)
        progress = await db.progress(user)
        if not progress["nivel"]:
            progress["nivel"] = 20
            await db.save_progress(user, progress)
        if initial:
            await db.record_activity(
                user,
                int(time.time()),
                "ficha_inicial",
                "Ficha de teste",
                "Preparada",
                "Atributos disponíveis em `!status`. Use `.missao` para começar.",
            )


async def prepare_first_tester(bot):
    # O primeiro testador é o responsável pela equipe desta aplicação no Discord.
    app = bot.application
    if (
        config.has_test_channel(config.NIGHT_VISION_ID)
        and app
        and app.id == 1582927189127725159
        and app.team
    ):
        await prepare_sheet(bot, app.team.owner_id, initial=True)
