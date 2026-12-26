from shutil import copy2, copytree
from zipfile import ZipFile

import pytest

from scripts.empacotar_discloud import FILES, ROOT, build


@pytest.fixture
def project(tmp_path):
    for file in FILES:
        copy2(ROOT / file, tmp_path / file)
    for folder in ("cogs", "data", "database"):
        copytree(ROOT / folder, tmp_path / folder)
    for folder in ("local", "bdfd", ".git", ".venv"):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "privado.txt").write_text("local")
    (tmp_path / ".env").write_text("DISCORD_TOKEN=simulado\n")
    (tmp_path / "local" / "murata.sqlite3").touch()
    return tmp_path


def test_zip_discloud(project):
    with ZipFile(build(project)) as archive:
        assert archive.testzip() is None
        config = dict(
            line.split("=", 1) for line in archive.read("discloud.config").decode().splitlines()
        )
        assert config["TYPE"] == "bot"
        assert config["MAIN"] == "main.py"
        assert int(config["RAM"]) >= 100
        names = set(archive.namelist())
        assert set(FILES) <= names
        assert "data/tecnicas/respiracoes/agua.json" in names
        assert "data/efeitos_luta/corte.gif" in names
        assert "cogs/ficha/cog.py" in names
        assert "database/migrations/004_historico.sql" in names
        assert ".env" not in names
        for name in names - set(FILES):
            assert name.startswith(("cogs/", "database/", "data/"))
            assert "__pycache__" not in name
            assert name.endswith((".sql", ".json", ".py")) or (
                name.startswith("data/efeitos_luta/") and name.endswith(".gif")
            )


def test_zip_privado_separado(project):
    private = build(project, with_env=True)
    update = build(project)
    with ZipFile(private) as first, ZipFile(update) as other:
        assert first.read(".env") == (project / ".env").read_bytes()
        assert set(first.namelist()) - set(other.namelist()) == {".env"}
    for content in ("DISCORD_TOKEN=", "DISCORD_TOKEN=simulado\nOUTRA_VARIAVEL=exemplo"):
        (project / ".env").write_text(content)
        with pytest.raises(ValueError):
            build(project, with_env=True)
