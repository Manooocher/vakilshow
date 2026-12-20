"""Checks that stop a production start while owner content or test data remain."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import DEV_DB_PASSWORD, CoreSettings
from app.repositories import catalog
from app.texts import fa

MARKER = "TODO_OWNER"


def texts_with_marker() -> list[str]:
    return sorted(
        name
        for name, value in vars(fa).items()
        if not name.startswith("_") and isinstance(value, str) and MARKER in value
    )


async def production_problems(settings: CoreSettings, session: AsyncSession) -> list[str]:
    problems = [f"text {name} still contains {MARKER}" for name in texts_with_marker()]
    for title, description in await catalog.active_texts(session):
        if MARKER in title or MARKER in description:
            problems.append(f"an active free file still contains {MARKER}")
            break
    samples = await catalog.count_active_samples(session)
    if samples:
        problems.append(f"{samples} sample file(s) are active")
    if settings.postgres_password.get_secret_value() == DEV_DB_PASSWORD:
        problems.append("the development database password is in use")
    return problems
