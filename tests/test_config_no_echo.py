"""A configuration error names the variables, never their values, on every way in.

Every settings field gets a value that carries a unique marker: a value the field refuses
where one exists, otherwise any text. Each entry point (the bot, the CLI commands, the health
check, the restore, the migrations) then runs as its own process, as on the server, and
nothing it prints may contain a marker. A new settings field fails this test until it is
given a refused value here or placed among the fields that accept any text.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.config import CoreSettings, RestoreSettings, Settings, StorageSettings, load

ROOT = Path(__file__).resolve().parent.parent

# A value each field refuses, with the field's marker in it.
REFUSED = {
    "app_env": "zqm01-nochoice",
    "database_port": "zqm02-notanumber",
    "log_level": "zqm03-nochoice",
    "referral_sources": "ZQM04-UPPERCASE",
    "retention_draft_days": "zqm05-notanumber",
    "retention_finished_days": "zqm06-notanumber",
    "retention_ticket_days": "zqm07-notanumber",
    "offline_copy_password": "zqm08short",
    "backup_public_key": "zqm09-not-a-key",
    "backup_retention_days": "zqm10-notanumber",
    "backup_alert_hours": "zqm11-notanumber",
    "data_encryption_key": "zqm12-not-base64!",
    "data_encryption_key_id": "zqm13-notanumber",
    "bot_token": "zqm14-not-a-token",
    "owner_telegram_id": "zqm15-notanumber",
    "rate_limit_per_minute": "zqm16-notanumber",
}
# Fields that take any text: they cannot fail, but must not be printed either.
ANY_TEXT = {
    "database_host": "zqm21-host",
    "database_name": "zqm22-name",
    "database_user": "zqm23-user",
    "postgres_password": "zqm24-password",
    "files_dir": "/nonexistent/zqm25-files",
    "uploads_dir": "/nonexistent/zqm26-uploads",
    "backup_dir": "/nonexistent/zqm27-backups",
    "telegram_proxy_url": "http://user:zqm28-secret@10.0.0.1:8080",
    "backup_private_key": "zqm29-private-key",
}
MARKER = "zqm"
CLASSES = (CoreSettings, StorageSettings, Settings, RestoreSettings)


def _environment() -> dict[str, str]:
    # Every settings variable is replaced, so nothing of the test container's own is used.
    return {**os.environ, **{name.upper(): v for name, v in {**REFUSED, **ANY_TEXT}.items()}}


def test_every_settings_field_is_covered() -> None:
    fields = {name for cls in CLASSES for name in cls.model_fields}
    assert fields == set(REFUSED) | set(ANY_TEXT), "give the new field a value above"
    assert not set(REFUSED) & set(ANY_TEXT)


@pytest.mark.parametrize("cls", CLASSES, ids=lambda c: c.__name__)
def test_load_names_every_refused_field_and_prints_no_value(
    cls: type[CoreSettings],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    for name, value in {**REFUSED, **ANY_TEXT}.items():
        monkeypatch.setenv(name.upper(), value)
    with pytest.raises(SystemExit) as exc:
        load(cls)
    message = str(exc.value)
    for name in REFUSED.keys() & cls.model_fields.keys():
        assert name.upper() in message
    out = capsys.readouterr()
    assert MARKER not in message.lower() + out.out.lower() + out.err.lower() + caplog.text.lower()


ENTRY_POINTS = {
    "bot": [sys.executable, "-m", "app"],
    "check-config": [sys.executable, "-m", "app.cli", "check-config"],
    "add-lawyer": [
        sys.executable, "-m", "app.cli", "add-lawyer", "--name", "x", "--licence-number", "1",
        "--issuer", "x", "--valid-until", "1406/12/29",
    ],
    "backup": [sys.executable, "-m", "app.cli", "backup"],
    "retention": [sys.executable, "-m", "app.cli", "retention", "--dry-run"],
    "restore": [sys.executable, "-m", "app.cli", "restore", "--from", "-"],
    "healthcheck": [sys.executable, "-m", "app.healthcheck"],
    "migrations": [sys.executable, "-m", "alembic", "upgrade", "head"],
}  # fmt: skip


@pytest.mark.parametrize("command", ENTRY_POINTS.values(), ids=ENTRY_POINTS.keys())
def test_no_entry_point_prints_a_value(command: list[str]) -> None:
    result = subprocess.run(  # noqa: S603
        command, cwd=ROOT, env=_environment(), capture_output=True, text=True, timeout=60,
        input="", check=False,
    )  # fmt: skip
    printed = result.stdout + result.stderr
    assert result.returncode != 0
    assert "Configuration error in environment variables:" in result.stderr, printed[-2000:]
    assert MARKER not in printed.lower(), printed[-2000:]
