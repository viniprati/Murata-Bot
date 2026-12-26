"""Histórias curtas e desafio coletivo do ambiente de testes."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from game import GameError

SEALS = 12
WORLD = "A Sentinela do Degelo"


async def world_progress(db, now):
    local = datetime.fromtimestamp(now, timezone(timedelta(hours=-3)))
    monday = (local - timedelta(days=local.weekday())).date()
    start = int(datetime.combine(monday, datetime.min.time(), local.tzinfo).timestamp())
    end = start + 7 * 86400
    return await db.weekly_contributions(start, end, SEALS), end


@dataclass(frozen=True)
class Scene:
    prompt: str
    right: str
    wrong: str
    clue: str


@dataclass(frozen=True)
class Contract:
    title: str
    kind: str
    emoji: str
    goal: str
    scenes: tuple[Scene, ...]
    ending: str


CONTRACTS = {
    "investigacao": Contract(
        "O corvo sem voz",
        "Investigação",
        "🔎",
        "Descubra onde esconderam as cartas que nunca chegaram ao posto.",
        (
            Scene(
                "A neve parou ao meio-dia. Há pegadas cobertas por uma camada fina e marcas de rodas com bordas nítidas. O mensageiro sumiu à tarde.",
                "Seguir as rodas",
                "Seguir as pegadas",
                "As rodas passaram depois da neve e levam ao moinho.",
            ),
            Scene(
                "O moinho está parado há meses. Há farinha branca no chão e lama úmida nos degraus do porão. Você só tem uma lanterna.",
                "Descer ao porão",
                "Examinar a farinha",
                "A lama ainda fresca denuncia uma visita ao porão.",
            ),
            Scene(
                "No porão há duas caixas lacradas. A fita do correio tem duas voltas e um nó cego. Uma caixa tem um laço perfeito.",
                "Abrir a caixa sem laço",
                "Desatar o laço",
                "O nó cego preservava o selo do correio.",
            ),
        ),
        "O corvo levanta voo com a primeira carta. As outras seguem sob sua guarda.",
    ),
    "escolta": Contract(
        "A última carroça",
        "Escolta",
        "🏮",
        "Leve remédios até a vila antes que o gelo feche o desfiladeiro.",
        (
            Scene(
                "O cavalo recua do rio. A ponte curta range sob a neve. A trilha de pedra dá uma volta de dez minutos e vocês têm vinte de folga.",
                "Pegar a trilha",
                "Cruzar a ponte",
                "Na trilha, a carroça evita as tábuas rachadas.",
            ),
            Scene(
                "Pedras rolam do alto. Um paredão se curva sobre a estrada à esquerda. À direita há campo aberto, ladeira abaixo.",
                "Abrigar sob a rocha",
                "Correr ladeira abaixo",
                "A saliência segura as pedras que atravessam o campo.",
            ),
            Scene(
                "Duas luzes surgem no nevoeiro. O posto combinado usa três lampejos curtos. A primeira luz é fixa. A segunda pisca e apaga duas vezes, depois mais uma.",
                "Seguir a segunda luz",
                "Seguir a luz fixa",
                "Os três lampejos marcam o portão seguro.",
            ),
        ),
        "O último frasco chega intacto. A curandeira chama a próxima família.",
    ),
    "infiltracao": Contract(
        "Máscaras de cinza",
        "Infiltração",
        "🎭",
        "Entre no arquivo da fortaleza e copie o mapa das passagens.",
        (
            Scene(
                "Os guardas deixam passar os cozinheiros com cestos vazios. Quem traz comida é revistado no portão. Você está no pátio de serviço.",
                "Levar um cesto vazio",
                "Carregar provisões",
                "A ronda dispensa os ajudantes que já entregaram a comida.",
            ),
            Scene(
                "Há uma linha fina de cinza intacta na soleira. O vigia confere o chão depois de cada ronda. A janela lateral está aberta.",
                "Entrar pela janela",
                "Usar a porta",
                "A janela deixa a linha de cinza intacta.",
            ),
            Scene(
                "O mapa foi costurado à mesa. Você tem carvão e papel fino. Falta um minuto para a troca da guarda.",
                "Copiar os traços",
                "Cortar as costuras",
                "O carvão revela o relevo do mapa sem deixar cortes.",
            ),
        ),
        "Na saída, você entrega a cópia ao batedor. A ronda passa sem notar a troca.",
    ),
}


async def check_contract(db, uid):
    if await db.panel_message("luta", uid) or await db.training(uid) or await db.hunting(uid):
        raise GameError("Termine a atividade em andamento antes de continuar o contrato.")
