"""Application settings, loaded from backend/.env (never from the CWD)."""
import re
from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

BACKEND_DIR = Path(__file__).resolve().parents[2]

_URL_RE = re.compile(r"^(?P<scheme>[\w+]+)://(?P<userinfo>.*)@(?P<host>[^@/:]+)(?::(?P<port>\d+))?/(?P<db>[^?]+)$")


def normalize_database_url(raw: str) -> URL:
    """Turn a (possibly sloppy) Postgres URL into a SQLAlchemy URL using psycopg 3.

    Supabase passwords often contain characters such as '@' that must be
    percent-encoded. A raw, unencoded password makes the URL ambiguous, so we
    treat the LAST '@' as the userinfo/host separator and encode the password
    ourselves. Already-encoded passwords are left untouched by SQLAlchemy.
    """
    raw = raw.strip().strip("'\"")
    query = ""
    if "?" in raw:
        raw, query = raw.split("?", 1)
    m = _URL_RE.match(raw)
    if not m:
        raise ValueError("DATABASE_URL is not in the form postgresql://user:password@host:port/dbname")
    user, _, password = m["userinfo"].partition(":")
    from urllib.parse import unquote

    # Supabase's dashboard shows "[YOUR-PASSWORD]"; the brackets are a
    # placeholder marker, not part of the password.
    if password.startswith("[") and password.endswith("]"):
        password = password[1:-1]

    return URL.create(
        drivername="postgresql+psycopg",
        username=unquote(user),
        password=unquote(password) if password else None,
        host=m["host"],
        port=int(m["port"]) if m["port"] else 5432,
        database=m["db"],
        query={k: v for k, v in (p.split("=", 1) for p in query.split("&") if "=" in p)},
    )


class Settings(BaseSettings):
    DATABASE_URL: str
    SECRET_KEY: str = ""  # JWT signing key; required (generated into .env on first setup)
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"
    SQL_ECHO: bool = False
    ENVIRONMENT: str = "development"
    MAX_UPLOAD_MB: int = 5

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("SECRET_KEY")
    @classmethod
    def _secret_required(cls, v: str) -> str:
        if len(v) < 32:
            raise ValueError("SECRET_KEY must be set in backend/.env and be at least 32 characters")
        return v

    @property
    def sqlalchemy_url(self) -> URL:
        return normalize_database_url(self.DATABASE_URL)

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
