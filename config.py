import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN", "").strip()
DATABASE_PATH = Path(os.getenv("DATABASE_PATH") or "local/murata.sqlite3")
if str(DATABASE_PATH) != ":memory:":
    DATABASE_PATH = ROOT / DATABASE_PATH
ALLOWED_GUILD_IDS = frozenset(
    int(value) for value in os.getenv("ALLOWED_GUILD_IDS", "").split(",") if value.strip()
)
LOG_CHANNEL_ID = int(os.getenv("LOG_CHANNEL_ID", "1555696552822177862") or 0)
PREFIXES = ("!", "-")
NIGHT_VISION_ID = 873215664553361478
TEST_CHANNEL_ID = 1586032043698163883
EXCLUSIVE_CHANNELS = {NIGHT_VISION_ID: TEST_CHANNEL_ID}
COLOR = 0x204C81
TEST_GUILD_ID = 1442105700246491189
TEST_REGISTRAR_ROLE_ID = 1582944150746304602

# IDs da Night Vision. Nos JSONs os IDs são strings para preservar a precisão.
HUMAN = 1014636837555408986
ONI = 1014637213771902986
HYBRID = 1115072994411298946
STUDENT = 1526459485873246218
MUZAN = 1115080264704598076
CLASSES = {
    HUMAN: ("Humano", "Apa", "rankhum"),
    ONI: ("Oni", "ApaOni", "rankoni"),
    HYBRID: ("Híbrido", "ApaHib", "rankoni"),
    STUDENT: ("Aluno", "Apa", "rankalu"),
    MUZAN: ("Muzan", "ApaMu", "rankoni"),
}
SLOT_ROLES = {"SlotFam": 1115212840958169148, "SlotRK": 1115480088545345566}
VIP_ROLES = {
    "akaza": 1160626655824461844,
    "tanjuro": 1160631025890775050,
    "rui": 1160631948302090330,
    "murata": 1160631560278646814,
}


def has_test_channel(guild_id):
    """A liberação só existe enquanto o bot estiver restrito ao canal de teste exato."""
    return guild_id == NIGHT_VISION_ID and EXCLUSIVE_CHANNELS.get(guild_id) == TEST_CHANNEL_ID


def in_test_mode(guild_id):
    return guild_id == TEST_GUILD_ID or has_test_channel(guild_id)
