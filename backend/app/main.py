import asyncio
import contextlib
from contextlib import asynccontextmanager

import redis.asyncio as redis
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api.auth import require_token
from .api.endpoints import whoami
from .api.errors import ERROR_CODE_HEADER
from .api.router import api_router
from .core.config import settings
from .core.logging import get_logger, setup_logging
from .services import gpuqueue
from .services.broadcast_helpers import close_redis_client
from .services.websockets import manager, resync_message

# from .middleware.logging import LoggingMiddleware  # TODO: Create if needed


# An idle subscription is pinged this often; a ping still unanswered at the next one means
# Redis is gone even though nothing closed the connection (hung, or the route dropped).
REDIS_PING_SECONDS = 5.0


async def redis_listener(app: FastAPI):
    """
    Listens to a Redis channel and broadcasts messages to WebSocket and SSE clients.
    Reconnects automatically with exponential backoff on failure.

    Redis pub/sub keeps nothing for an absent subscriber, so the clients are told (LU1):
    ``manager.live`` is true only while the subscription is confirmed, and a subscription
    that follows a gap sends every client one ``resync``. Both hang on Redis's own
    ``subscribe`` confirmation, because redis-py may reconnect and resubscribe inside
    ``get_message`` without raising anything here.
    """
    logger = get_logger("redis_listener")
    backoff = 1  # seconds; doubles on each failure, capped at 60
    # Whether something may have been published that this worker did not hear. Not before
    # the first subscription at startup; from then on, any new confirmation ends a gap.
    gap = False

    while True:
        redis_client = None
        pubsub = None
        try:
            redis_client = redis.from_url(
                f"redis://{settings.REDIS_HOST}:{settings.REDIS_PORT}"
            )
            pubsub = redis_client.pubsub()
            await pubsub.subscribe("updates")
            unanswered_ping = False

            while True:
                message = await pubsub.get_message(timeout=REDIS_PING_SECONDS)
                if message is None:
                    if unanswered_ping:
                        raise redis.ConnectionError("Redis stopped answering")
                    unanswered_ping = True
                    await pubsub.ping()
                    continue
                unanswered_ping = False
                if message.get("type") == "subscribe":
                    backoff = 1  # reset on successful connect
                    manager.live = True
                    logger.info("redis_listener_connected", extra={"after_gap": gap})
                    if gap:
                        await manager.broadcast(resync_message())
                    gap = True
                elif message.get("type") == "message":
                    logger.info(
                        "redis_message_received",
                        extra={"message_data": message["data"].decode("utf-8")},
                    )
                    await manager.broadcast(message["data"].decode("utf-8"))
                await asyncio.sleep(0.1)

        except asyncio.CancelledError:
            logger.info("redis_listener_cancelled")
            break  # clean shutdown — do not retry

        except Exception as e:
            manager.live = False
            gap = True
            logger.error(
                "redis_listener_error",
                extra={"error": str(e), "retry_in_seconds": backoff},
                exc_info=True,
            )
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 60)

        finally:
            manager.live = False
            for resource in (pubsub, redis_client):
                if resource is not None:
                    with contextlib.suppress(Exception):
                        await resource.aclose()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Setup logging first
    setup_logging()
    logger = get_logger("startup")

    # Startup
    logger.info("Application starting up...")
    # Start the Redis listener as a background task
    listener_task = asyncio.create_task(redis_listener(app))
    yield
    # Shutdown
    logger.info("Application shutting down...")
    # Background jobs may hold or wait for a GPU (GQ1); other projects want it back now
    await gpuqueue.close()
    listener_task.cancel()
    await listener_task
    await close_redis_client()


app = FastAPI(title="Kyokki API", lifespan=lifespan)

# Add logging middleware (TODO: uncomment when middleware is created)
# app.add_middleware(LoggingMiddleware)

# CORS — origins configured via ALLOWED_ORIGINS env var (comma-separated)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=[ERROR_CODE_HEADER],
)

# AG1: every /api route, current and future, needs a token once KYOKKI_API_TOKENS
# is set (the dependency lets everything through while it is empty).
api_auth = [Depends(require_token)]
app.include_router(api_router, prefix="/api", dependencies=api_auth)
app.include_router(whoami.router, prefix="/api", dependencies=api_auth, tags=["auth"])


@app.get("/")
def read_root():
    return {"message": "Welcome to Kyokki API"}
