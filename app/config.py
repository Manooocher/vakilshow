"""Settings loaded from the environment. Secrets are SecretStr and never printed."""

from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

DEV_DB_PASSWORD = "dev-only-password"  # noqa: S105  # local Docker network only; refused in production


class DatabaseSettings(BaseSettings):
    """The subset migrations and the health check need: no bot token."""

    model_config = SettingsConfigDict(extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    database_host: str = "db"
    database_port: int = 5432
    database_name: str = "app"
    database_user: str = "app"
    postgres_password: SecretStr = SecretStr(DEV_DB_PASSWORD)

    def database_url(self) -> URL:
        return URL.create(
            drivername="postgresql+asyncpg",
            username=self.database_user,
            password=self.postgres_password.get_secret_value(),
            host=self.database_host,
            port=self.database_port,
            database=self.database_name,
        )


class Settings(DatabaseSettings):
    bot_token: SecretStr
    owner_telegram_id: int
    files_dir: Path = Path("/data/files")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"
