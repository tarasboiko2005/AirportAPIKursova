import subprocess
from functools import lru_cache
from importlib.metadata import version
from pathlib import Path

from airport.config import get_settings

# Read from package metadata (i.e. pyproject.toml) so the version lives in one place.
APP_VERSION = version("airport-api")


@lru_cache
def get_git_commit() -> str:
    """Commit hash: GIT_COMMIT env (deploy), else git (local), else "unknown"."""
    from_env = get_settings().git_commit
    if from_env:
        return from_env

    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=Path(__file__).parent,  # do not depend on the launch directory
            capture_output=True,
            text=True,
            check=True,
            timeout=2,
        )
    except (OSError, subprocess.SubprocessError):
        # git is not installed, this is not a repository, or the command hung
        return "unknown"
    return result.stdout.strip() or "unknown"
