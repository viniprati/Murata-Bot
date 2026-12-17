from .batalhas import Batalhas
from .habilidades import Habilidades
from .historico import Historico
from .personagens import Personagens
from .vinculos import Vinculos


class Guild(Personagens, Habilidades, Vinculos, Batalhas, Historico):
    """Operações da mesma transação, limitadas ao servidor da sessão."""
