"""The «تنظیم دادخواست» ban also catches ZWNJ, Arabic letters and odd spaces (verifier F5).

Revision ID: 0004
Revises: 0003
"""

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | None = None
depends_on: str | None = None

# Copied from app.models (migrations do not import application code).
FOLD_FROM = "يكى"
FOLD_TO = "یکی"
STRIP = " \t\n\r\u00a0\u200b\u200c\u200d\u200e\u200f\u2009\u202f\ufeff\u0640"
FOLDED = "تنظیمدادخواست"
PETITION = "تنظیم دادخواست"


def _folded(column: str) -> str:
    return f"position('{FOLDED}' in translate({column}, '{FOLD_FROM}{STRIP}', '{FOLD_TO}')) = 0"


def upgrade() -> None:
    # If a service already offers it in a folded form, this fails: rename it with
    # set-service first. Release 1 has no such data (greenfield).
    op.drop_constraint(op.f("ck_services_no_petition_drafting"), "services")
    op.create_check_constraint(
        "no_petition_drafting",
        "services",
        f"{_folded('title')} AND {_folded('description')}",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_services_no_petition_drafting"), "services")
    op.create_check_constraint(
        "no_petition_drafting",
        "services",
        f"title NOT LIKE '%{PETITION}%' AND description NOT LIKE '%{PETITION}%'",
    )
