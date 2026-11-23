"""Configuration via variables d'environnement (12-factor)."""
import os
from dataclasses import dataclass
from pathlib import Path


def _env_bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    session_ttl_days: int = 30      # durée de vie (glissante) de la session
    cookie_secure: bool = False     # passer à true derrière HTTPS
    enable_docs: bool = False       # expose /api/docs (Swagger) si true

    @property
    def db_path(self) -> Path:
        return self.data_dir / "banque.db"

    @property
    def legacy_json_path(self) -> Path:
        # Même nom/dossier que l'ancienne appli : monter l'ancien dossier `data/` suffit.
        return self.data_dir / "banque_data.json"

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            data_dir=Path(os.getenv("DATA_DIR", "data")),
            session_ttl_days=max(1, int(os.getenv("SESSION_TTL_DAYS", "30"))),
            cookie_secure=_env_bool("COOKIE_SECURE", False),
            enable_docs=_env_bool("ENABLE_DOCS", False),
        )
