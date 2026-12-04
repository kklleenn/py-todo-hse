from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class AppError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


async def handle_app_error(_: Request, error: AppError):
    headers = {"WWW-Authenticate": "Bearer"} if error.status == 401 else None
    return JSONResponse(
        {"detail": str(error)}, status_code=error.status, headers=headers
    )


async def handle_validation_error(_: Request, error: RequestValidationError):
    details = [
        {key: issue[key] for key in ("loc", "msg", "type")}
        for issue in error.errors()
    ]
    return JSONResponse({"detail": details}, status_code=422)
