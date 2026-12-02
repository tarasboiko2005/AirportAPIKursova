import subprocess
from functools import lru_cache
from importlib.metadata import version
from pathlib import Path

from airport.config import get_settings

# Версія береться з метаданих пакета, тобто з pyproject.toml, щоб вона жила в одному місці.
APP_VERSION = version("airport-api")


@lru_cache
def get_git_commit() -> str:
    """Хеш коміту: змінна GIT_COMMIT (деплой), інакше git (локально), інакше "unknown"."""
    from_env = get_settings().git_commit
    if from_env:
        return from_env

    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=Path(__file__).parent,  # не залежати від поточної директорії запуску
            capture_output=True,
            text=True,
            check=True,
            timeout=2,
        )
    except (OSError, subprocess.SubprocessError):
        # git не встановлений, це не репозиторій або команда зависла
        return "unknown"
    return result.stdout.strip() or "unknown"
