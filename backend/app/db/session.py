from collections.abc import AsyncGenerator

from fastapi import BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

engine = create_async_engine(settings.DATABASE_URL, pool_pre_ping=True)
AsyncSessionLocal = async_sessionmaker(
    engine, class_=AsyncSession, expire_on_commit=False
)


async def get_db(
    background_tasks: BackgroundTasks,
) -> AsyncGenerator[AsyncSession, None]:
    """Dependency for getting async database sessions.

    The session ends before the request's background tasks run. FastAPI itself closes a
    ``yield`` dependency before or after them depending on its version, and a job that waits
    hours for a GPU (GQ1) would keep a pooled connection all that time. Dependencies are
    resolved before the endpoint runs, so this is the first task of every request.
    """
    async with AsyncSessionLocal() as session:
        background_tasks.add_task(_end, session)
        yield session


async def _end(session: AsyncSession) -> None:
    """Give the connection back. Never raises: the tasks after this one must still run."""
    try:
        await session.close()
    except Exception as exc:  # noqa: BLE001 - see above
        logger.warning(
            "Could not end a request's database session", extra={"error": repr(exc)}
        )
