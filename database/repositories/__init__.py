from .batalhas import Batalhas
from .fichas import Fichas
from .habilidades import Habilidades
from .historico import Historico
from .missoes import Missoes
from .personagens import Personagens
from .vinculos import Vinculos


class Guild(Fichas, Personagens, Habilidades, Vinculos, Batalhas, Missoes, Historico):
    """Operações da mesma transação, limitadas ao servidor da sessão."""
