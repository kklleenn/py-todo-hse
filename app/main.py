import asyncio
from contextlib import asynccontextmanager, suppress
from zoneinfo import ZoneInfo

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from redis import Redis
from redis.asyncio import Redis as AsyncRedis
from redis.backoff import NoBackoff
from redis.retry import Retry

from app.core.config import Settings
from app.core.database import make_engine
from app.core.errors import (
    AppError,
    handle_app_error,
    handle_validation_error,
)
from app.core.request_logging import RequestLoggingMiddleware, open_http_log
from app.features.backup.transport import router as backup_router
from app.features.statistics.transport import router as statistics_router
from app.features.tasks.reminders import watch_deadlines
from app.features.tasks.transport import router as tasks_router
from app.features.users.transport import router as users_router
from app.features.web.transport import router as web_router


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.engine = make_engine(settings.database_url)
        redis_client = deadline_redis = deadline_worker = None
        try:
            if settings.redis_url:
                redis_client = Redis.from_url(
                    settings.redis_url,
                    socket_connect_timeout=0.25,
                    socket_timeout=0.25,
                    retry=Retry(NoBackoff(), 0),
                )
                timezone = ZoneInfo(settings.deadline_timezone)
                deadline_redis = AsyncRedis.from_url(
                    settings.redis_url,
                    decode_responses=True,
                    socket_connect_timeout=1,
                    socket_timeout=2,
                )
                deadline_worker = asyncio.create_task(
                    watch_deadlines(deadline_redis, app.state.engine, timezone)
                )
            app.state.redis = redis_client
            with open_http_log(settings.logger_folder) as logger:
                app.state.http_log = logger
                yield
        finally:
            if deadline_worker is not None:
                deadline_worker.cancel()
                with suppress(asyncio.CancelledError):
                    await deadline_worker
            if deadline_redis is not None:
                await deadline_redis.aclose()
            if redis_client is not None:
                redis_client.close()
            app.state.engine.dispose()

    app = FastAPI(title="Список дел", version="1.0", lifespan=lifespan)
    app.state.settings = settings
    app.add_middleware(RequestLoggingMiddleware)
    app.add_exception_handler(AppError, handle_app_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.include_router(users_router, prefix="/api/v1")
    app.include_router(tasks_router, prefix="/api/v1")
    app.include_router(statistics_router, prefix="/api/v1")
    app.include_router(backup_router, prefix="/api/v1")
    app.include_router(web_router)

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    return app


app = create_app()
