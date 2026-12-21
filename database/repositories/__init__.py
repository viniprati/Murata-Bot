from .batalhas import Batalhas
from .fichas import Fichas
from .habilidades import Habilidades
from .historico import Historico
from .personagens import Personagens
from .vinculos import Vinculos


class Guild(Fichas, Personagens, Habilidades, Vinculos, Batalhas, Historico):
    """Operações da mesma transação, limitadas ao servidor da sessão."""
