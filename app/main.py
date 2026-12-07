from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError

from app.core.config import Settings
from app.core.database import make_engine
from app.core.errors import (
    AppError,
    handle_app_error,
    handle_validation_error,
)
from app.core.request_logging import RequestLoggingMiddleware, open_http_log
from app.features.statistics.transport import router as statistics_router
from app.features.tasks.transport import router as tasks_router
from app.features.users.transport import router as users_router


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.engine = make_engine(settings.database_url)
        try:
            with open_http_log(settings.logger_folder) as logger:
                app.state.http_log = logger
                yield
        finally:
            app.state.engine.dispose()

    app = FastAPI(title="Список дел", version="1.0", lifespan=lifespan)
    app.state.settings = settings
    app.add_middleware(RequestLoggingMiddleware)
    app.add_exception_handler(AppError, handle_app_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.include_router(users_router, prefix="/api/v1")
    app.include_router(tasks_router, prefix="/api/v1")
    app.include_router(statistics_router, prefix="/api/v1")

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    return app


app = create_app()
