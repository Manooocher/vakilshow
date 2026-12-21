"""Settings loaded from the environment. Secrets are SecretStr and never printed."""

import re
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, SecretStr, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

from app.backup.crypto import load_public_key
from app.crypto import Cipher, decode_key

_TOKEN_FORMAT = re.compile(r"\d{1,20}:[A-Za-z0-9_-]{20,}")
_SOURCE_FORMAT = re.compile(r"[a-z][a-z0-9_]{0,31}")
MIN_OFFLINE_PASSWORD = 12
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
    # Retention in days (OD_D13, the OWNER's decision; BRIEF §28: no period without legal
    # review). Unset: nothing is erased automatically, and production does not start.
    retention_draft_days: int | None = Field(default=None, ge=1, le=36500)
    retention_finished_days: int | None = Field(default=None, ge=1, le=36500)
    retention_ticket_days: int | None = Field(default=None, ge=1, le=36500)
    # The OWNER opens the offline copy of open cases with this password (docs/runbooks/
    # continuity.md). Unset: no offline copy, and production does not start.
    offline_copy_password: SecretStr | None = None
    # Backups (docs/runbooks/backup-restore.md). The public key encrypts them; the private key
    # that opens them is kept off the server. Unset: no backup, and production does not start.
    backup_public_key: str | None = None
    backup_dir: Path = Path("/data/backups")
    # Days a backup stays on the server (OD_D13, the OWNER's decision). Unset: none is deleted,
    # and production does not start. The newest good backup is always kept.
    backup_retention_days: int | None = Field(default=None, ge=1, le=36500)
    # The OWNER is told when no backup succeeded for this long (a technical default, A-42).
    backup_alert_hours: int = Field(default=26, ge=1, le=720)

    @field_validator("backup_public_key")
    @classmethod
    def _backup_key(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        load_public_key(value.strip())
        return value.strip()

    @field_validator("offline_copy_password")
    @classmethod
    def _offline_password(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None and len(value.get_secret_value()) < MIN_OFFLINE_PASSWORD:
            raise ValueError(f"at least {MIN_OFFLINE_PASSWORD} characters")
        return value

    @field_validator("referral_sources")
    @classmethod
    def _sources_format(cls, value: str) -> str:
        for code in value.split(","):
            if code.strip() and not _SOURCE_FORMAT.fullmatch(code.strip()):
                raise ValueError("source codes are lowercase letters, digits and _")
        return value

    def retention_unset(self) -> list[str]:
        names = ("retention_draft_days", "retention_finished_days", "retention_ticket_days")
        return [name.upper() for name in names if getattr(self, name) is None]

    def allowed_sources(self) -> frozenset[str]:
        return frozenset(c.strip() for c in self.referral_sources.split(",") if c.strip())

    def secrets(self) -> list[str]:
        offline = self.offline_copy_password
        return [self.postgres_password.get_secret_value()] + (
            [] if offline is None else [offline.get_secret_value()]
        )

    def database_url(self) -> URL:
        return URL.create(
            drivername="postgresql+asyncpg",
            username=self.database_user,
            password=self.postgres_password.get_secret_value(),
            host=self.database_host,
            port=self.database_port,
            database=self.database_name,
        )


class StorageSettings(CoreSettings):
    """The stored data and the key that reads it: the bot, backups and the restore test."""

    # Encrypts form answers and uploaded documents. Never stored beside the data.
    data_encryption_key: SecretStr
    data_encryption_key_id: int = Field(default=1, ge=1, le=255)
    # Encrypted uploads. Kept apart from the public free files.
    uploads_dir: Path = Path("/data/uploads")

    @field_validator("data_encryption_key")
    @classmethod
    def _key_format(cls, value: SecretStr) -> SecretStr:
        decode_key(value.get_secret_value())
        return value

    @model_validator(mode="after")
    def _separate_dirs(self) -> Self:
        # The retention sweep deletes unknown files in uploads_dir; the free files must never
        # be among them.
        uploads, files = self.uploads_dir.resolve(), self.files_dir.resolve()
        if uploads == files or uploads.is_relative_to(files) or files.is_relative_to(uploads):
            raise ValueError("UPLOADS_DIR and FILES_DIR must be separate folders")
        return self

    def cipher(self) -> Cipher:
        return Cipher(
            decode_key(self.data_encryption_key.get_secret_value()), self.data_encryption_key_id
        )

    def secrets(self) -> list[str]:
        return [*super().secrets(), self.data_encryption_key.get_secret_value()]


class Settings(StorageSettings):
    bot_token: SecretStr
    owner_telegram_id: int
    # Optional: http://host:port or socks5://host:port when Telegram is reachable only
    # through a proxy. Treated as a secret because it may contain a password.
    telegram_proxy_url: SecretStr | None = None
    # Messages and button presses one person may send in a minute (A-43; a technical limit).
    rate_limit_per_minute: int = Field(default=30, ge=5, le=1000)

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


class RestoreSettings(StorageSettings):
    """The restore test: an empty database and folders, the backup's private key."""

    backup_private_key: SecretStr

    def secrets(self) -> list[str]:
        return [*super().secrets(), self.backup_private_key.get_secret_value()]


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
