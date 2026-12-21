"""Configuration errors name the variable, never its value."""

import pytest

from app.backup.crypto import generate_keypair
from app.config import RestoreSettings, Settings, load


def test_bad_value_is_not_echoed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OWNER_TELEGRAM_ID", "my-private-value-123")
    with pytest.raises(SystemExit) as exc:
        load(Settings)
    message = str(exc.value)
    assert "OWNER_TELEGRAM_ID" in message
    assert "my-private-value-123" not in message


def test_missing_token_is_named(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BOT_TOKEN")
    with pytest.raises(SystemExit) as exc:
        load(Settings)
    assert "BOT_TOKEN (missing)" in str(exc.value)


def test_secrets_are_hidden_in_repr() -> None:
    settings = load(Settings)
    assert settings.bot_token.get_secret_value() not in repr(settings)
    assert settings.postgres_password.get_secret_value() not in repr(settings)


def test_placeholder_token_is_rejected_without_echo(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BOT_TOKEN", "...")
    with pytest.raises(SystemExit) as exc:
        load(Settings)
    assert "BOT_TOKEN (value_error)" in str(exc.value)
    assert "'...'" not in str(exc.value)


def test_proxy_is_used_and_treated_as_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    from aiogram.client.session.aiohttp import AiohttpSession

    from app.bot.dispatcher import build_bot

    monkeypatch.setenv("TELEGRAM_PROXY_URL", "http://user:pass-123@10.0.0.1:8080")
    settings = load(Settings)
    assert "pass-123" not in repr(settings)
    assert "http://user:pass-123@10.0.0.1:8080" in settings.secrets()
    proxy = settings.telegram_proxy_url
    assert proxy is not None
    bot = build_bot(settings.bot_token.get_secret_value(), proxy=proxy.get_secret_value())
    assert isinstance(bot.session, AiohttpSession)
    assert bot.session.proxy == "http://user:pass-123@10.0.0.1:8080"


# Slice 6: backup settings.


def test_a_bad_backup_key_is_named_not_echoed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BACKUP_PUBLIC_KEY", "vkb-public-not-a-key-777")
    with pytest.raises(SystemExit) as exc:
        load(Settings)
    assert "BACKUP_PUBLIC_KEY" in str(exc.value)
    assert "not-a-key-777" not in str(exc.value)


def test_the_private_backup_key_is_never_accepted_as_the_public_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret, public = generate_keypair()
    monkeypatch.setenv("BACKUP_PUBLIC_KEY", secret)
    with pytest.raises(SystemExit):
        load(Settings)
    monkeypatch.setenv("BACKUP_PUBLIC_KEY", public)
    assert load(Settings).backup_public_key == public


def test_restore_needs_the_private_key_and_hides_it(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BACKUP_PRIVATE_KEY", raising=False)
    with pytest.raises(SystemExit) as exc:
        load(RestoreSettings)
    assert "BACKUP_PRIVATE_KEY (missing)" in str(exc.value)
    secret, _ = generate_keypair()
    monkeypatch.setenv("BACKUP_PRIVATE_KEY", secret)
    restoring = load(RestoreSettings)
    assert secret not in repr(restoring)
    assert secret in restoring.secrets()


def test_the_restore_needs_no_bot_token(monkeypatch: pytest.MonkeyPatch) -> None:
    """The restore environment must not be able to talk to Telegram as the bot."""
    monkeypatch.delenv("BOT_TOKEN")
    monkeypatch.setenv("BACKUP_PRIVATE_KEY", generate_keypair()[0])
    assert not hasattr(load(RestoreSettings), "bot_token")


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("BACKUP_RETENTION_DAYS", "0"),
        ("BACKUP_ALERT_HOURS", "0"),
        ("RATE_LIMIT_PER_MINUTE", "1"),
    ],
)
def test_out_of_range_numbers_are_refused(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    monkeypatch.setenv(name, value)
    with pytest.raises(SystemExit) as exc:
        load(Settings)
    assert name in str(exc.value)
