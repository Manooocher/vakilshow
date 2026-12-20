"""Settings loaded from the environment. Secrets are SecretStr and never printed."""

import re
from pathlib import Path
from typing import Literal

from pydantic import SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

_TOKEN_FORMAT = re.compile(r"\d{1,20}:[A-Za-z0-9_-]{20,}")
_SOURCE_FORMAT = re.compile(r"[a-z][a-z0-9_]{0,31}")
DEV_DB_PASSWORD = "dev-only-password"  # noqa: S105  # local Docker network only; refused in production


class CoreSettings(BaseSettings):
    """What migrations, the health check and operator commands need: no bot token."""

    model_config = SettingsConfigDict(extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    database_host: str = "db"
    database_port: int = 5432
    database_name: str = "app"
    database_user: str = "app"
    postgres_password: SecretStr = SecretStr(DEV_DB_PASSWORD)
    files_dir: Path = Path("/data/files")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    # Deep-link source codes the bot records, comma separated. Others are stored as "other".
    referral_sources: str = "tg_channel,ig_bio,offline_event"

    @field_validator("referral_sources")
    @classmethod
    def _sources_format(cls, value: str) -> str:
        for code in value.split(","):
            if code.strip() and not _SOURCE_FORMAT.fullmatch(code.strip()):
                raise ValueError("source codes are lowercase letters, digits and _")
        return value

    def allowed_sources(self) -> frozenset[str]:
        return frozenset(c.strip() for c in self.referral_sources.split(",") if c.strip())

    def secrets(self) -> list[str]:
        return [self.postgres_password.get_secret_value()]

    def database_url(self) -> URL:
        return URL.create(
            drivername="postgresql+asyncpg",
            username=self.database_user,
            password=self.postgres_password.get_secret_value(),
            host=self.database_host,
            port=self.database_port,
            database=self.database_name,
        )


class Settings(CoreSettings):
    bot_token: SecretStr
    owner_telegram_id: int
    # Optional: http://host:port or socks5://host:port when Telegram is reachable only
    # through a proxy. Treated as a secret because it may contain a password.
    telegram_proxy_url: SecretStr | None = None

    @field_validator("bot_token")
    @classmethod
    def _token_format(cls, value: SecretStr) -> SecretStr:
        if not _TOKEN_FORMAT.fullmatch(value.get_secret_value()):
            raise ValueError("not a bot token from BotFather")
        return value

    def secrets(self) -> list[str]:
        extra = [self.bot_token, self.telegram_proxy_url]
        return super().secrets() + [v.get_secret_value() for v in extra if v is not None]

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


def load[T: CoreSettings](cls: type[T]) -> T:
    """Load settings; on error name the variables only, never their values."""
    try:
        return cls()
    except ValidationError as exc:
        problems = ", ".join(
            f"{'.'.join(str(p) for p in err['loc']).upper()} ({err['type']})"
            for err in exc.errors()
        )
        raise SystemExit(f"Configuration error in environment variables: {problems}") from None
