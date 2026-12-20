"""Docker health check: exit 0 when the database answers and the heartbeat is fresh."""

import asyncio
import sys

from app.config import DatabaseSettings, load
from app.db import create_engine, create_sessionmaker
from app.repositories import heartbeat as repo
from app.services.heartbeat import NAME, health_problems, now_utc


async def check() -> list[str]:
    engine = create_engine(load(DatabaseSettings))
    try:
        async with create_sessionmaker(engine)() as session:
            beat = await repo.get(session, NAME)
            return health_problems(beat, now_utc())
    except Exception as exc:
        return [f"database unavailable ({type(exc).__name__})"]
    finally:
        await engine.dispose()


def main() -> int:
    problems = asyncio.run(check())
    print("healthy" if not problems else "unhealthy: " + "; ".join(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
