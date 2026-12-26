"""Gera o ZIP da Discloud com os arquivos de execução na raiz."""

import argparse
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    "discloud.config",
    "main.py",
    "config.py",
    "game.py",
    "equipamentos.py",
    "maestrias.py",
    "utils.py",
    "requirements.txt",
)
PATTERNS = (
    "cogs/**/*.py",
    "data/**/*.json",
    "data/efeitos_luta/*.gif",
    "database/**/*.py",
    "database/migrations/*.sql",
)


def build(root=ROOT, *, with_env=False):
    paths = [root / name for name in FILES]
    for pattern in PATTERNS:
        matches = sorted(root.glob(pattern))
        if not matches:
            raise FileNotFoundError(f"Faltam arquivos para {pattern}.")
        paths.extend(matches)
    if with_env:
        env = dotenv_values(root / ".env", interpolate=False)
        if not (env.get("DISCORD_TOKEN") or "").strip():
            raise ValueError("Preencha DISCORD_TOKEN no .env antes de gerar o ZIP privado.")
        if env.keys() - {"DISCORD_TOKEN", "ALLOWED_GUILD_IDS", "LOG_CHANNEL_ID", "DATABASE_PATH"}:
            raise ValueError(
                "O .env contém variáveis de outros serviços. Separe-as antes do envio."
            )
        paths.append(root / ".env")

    name = "Murata-Discloud-privado.zip" if with_env else "Murata-Discloud.zip"
    target = root / "dist" / name
    target.parent.mkdir(exist_ok=True)
    # O arquivo temporário nasce com acesso restrito ao usuário e só substitui o ZIP ao final.
    with NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
        temp = Path(tmp.name)
    try:
        with ZipFile(temp, "w", ZIP_DEFLATED) as archive:
            for path in paths:
                archive.write(path, path.relative_to(root))
        temp.replace(target)
    finally:
        temp.unlink(missing_ok=True)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--com-env", action="store_true", help="Inclui o .env no ZIP privado.")
    args = parser.parse_args()
    try:
        result = build(with_env=args.com_env)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(result)
    if args.com_env:
        print("Este ZIP contém o token do bot. Envie apenas ao painel privado da Discloud.")
    else:
        print("ZIP sem credenciais. Configure o .env na raiz da aplicação.")
