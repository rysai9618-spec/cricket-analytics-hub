"""Server-only configuration, independent of src.config and its side effects."""
from dataclasses import dataclass
from pathlib import Path
import os
from collections.abc import Mapping

from dotenv import dotenv_values
from pydantic import SecretStr
from sqlalchemy import URL

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class ConfigurationError(Exception):
    """Its message deliberately contains no field values or input exception."""


@dataclass(frozen=True, repr=False)
class Settings:
    host: str
    port: int
    user: str
    password: SecretStr
    database: str
    connect_timeout: int = 3
    read_timeout: int = 5
    pool_timeout: int = 3

    @property
    def url(self) -> URL:
        return URL.create("mysql+pymysql", username=self.user,
                          password=self.password.get_secret_value(),
                          host=self.host, port=self.port, database=self.database)


def load_settings(root: Path = PROJECT_ROOT,
                  environment: Mapping[str, str] | None = None) -> Settings:
    # Parse only this file; no cwd search, interpolation, env mutation or logging.
    values = dict(dotenv_values(root / ".env", interpolate=False))
    values.update(os.environ if environment is None else environment)
    try:
        host = values.get("DB_HOST") or "localhost"
        port = int(values.get("DB_PORT") or "3306")
        user = values.get("DB_USER")
        database = values.get("DB_NAME")
        password = values.get("DB_PASSWORD")
        if not user or not database or password is None or not 1 <= port <= 65535:
            raise ValueError
        return Settings(host, port, user, SecretStr(password), database)
    except (ValueError, TypeError):
        raise ConfigurationError("Database configuration is unavailable or invalid.") from None
