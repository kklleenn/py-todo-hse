import re
from math import ceil
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.concurrency import run_in_threadpool

from app.core.database import DB
from app.core.domain import now_utc
from app.core.errors import AppError
from app.core.models import User
from app.features.users.repository import UsersRepository
from app.features.users.schemas import (
    BrowserAccess,
    BrowserCredentials,
    Credentials,
    PasswordChange,
    Refresh,
    Registration,
    Tokens,
    UserView,
)
from app.features.users.service import IssuedSession, UsersService, digest

router = APIRouter(tags=["Аккаунт"])
bearer = HTTPBearer(auto_error=False)
SESSION_COOKIE = "py_todo_session"
COOKIE_PATH = "/api/v1/auth"
COOKIE_VALUE = re.compile(r"(browser|week)\.([A-Za-z0-9_-]{43})")


def browser_cookie(request: Request) -> re.Match[str] | None:
    return COOKIE_VALUE.fullmatch(request.cookies.get(SESSION_COOKIE, ""))


def set_browser_cookie(
    request: Request,
    response: Response,
    issued: IssuedSession,
    remember: bool,
) -> BrowserAccess:
    prefix = "week" if remember else "browser"
    remaining = max(0, ceil((issued.expires_at - now_utc()).total_seconds()))
    response.set_cookie(
        SESSION_COOKIE,
        f"{prefix}.{issued.tokens.refresh_token}",
        max_age=remaining if remember else None,
        httponly=True,
        secure=request.url.scheme == "https",
        samesite="strict",
        path=COOKIE_PATH,
    )
    response.headers["Cache-Control"] = "no-store"
    return BrowserAccess(access_token=issued.tokens.access_token)


def clear_browser_cookie(request: Request, response: Response) -> None:
    response.delete_cookie(
        SESSION_COOKIE,
        path=COOKIE_PATH,
        httponly=True,
        secure=request.url.scheme == "https",
        samesite="strict",
    )


def get_users_service(db: DB):
    return UsersService(UsersRepository(db))


Accounts = Annotated[UsersService, Depends(get_users_service)]


def get_access_token(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(bearer)
    ],
) -> str:
    if credentials is None or len(credentials.credentials) != 43:
        raise AppError(401, "Войдите в аккаунт")
    return credentials.credentials


AccessToken = Annotated[str, Depends(get_access_token)]


def get_current_user(token: AccessToken, accounts: Accounts) -> User:
    return accounts.authenticate(token)


CurrentUser = Annotated[User, Depends(get_current_user)]


@router.post("/auth/register", status_code=201)
async def register(data: Registration, accounts: Accounts) -> UserView:
    user = await run_in_threadpool(accounts.register, data)
    return UserView.model_validate(user)


@router.post("/auth/login")
async def login(data: Credentials, accounts: Accounts) -> Tokens:
    issued = await run_in_threadpool(accounts.login, data)
    return issued.tokens


@router.post("/auth/refresh")
async def refresh(data: Refresh, accounts: Accounts) -> Tokens:
    issued = await run_in_threadpool(accounts.refresh, data.refresh_token)
    return issued.tokens


@router.post("/auth/session")
async def open_browser_session(
    data: BrowserCredentials,
    request: Request,
    response: Response,
    accounts: Accounts,
) -> BrowserAccess:
    issued = await run_in_threadpool(accounts.login, data)
    previous = browser_cookie(request)
    if previous:
        await run_in_threadpool(accounts.revoke_refresh, previous[2])
    return set_browser_cookie(request, response, issued, data.remember_me)


@router.put("/auth/session")
async def restore_browser_session(
    request: Request, response: Response, accounts: Accounts
) -> BrowserAccess:
    cookie = browser_cookie(request)
    if not cookie:
        raise AppError(401, "Войдите в аккаунт")
    issued = await run_in_threadpool(
        accounts.refresh, cookie[2], keep_expiry=True
    )
    return set_browser_cookie(request, response, issued, cookie[1] == "week")


@router.delete("/auth/session", status_code=204)
async def close_browser_session(
    request: Request, accounts: Accounts
) -> Response:
    cookie = browser_cookie(request)
    if cookie:
        await run_in_threadpool(accounts.revoke_refresh, cookie[2])
    response = Response(status_code=204)
    clear_browser_cookie(request, response)
    return response


@router.post("/auth/change-password", status_code=204)
async def change_password(
    data: PasswordChange,
    user: CurrentUser,
    accounts: Accounts,
    request: Request,
) -> Response:
    await run_in_threadpool(
        accounts.change_password,
        user,
        data.current_password,
        data.new_password,
    )
    response = Response(status_code=204)
    clear_browser_cookie(request, response)
    return response


@router.post("/auth/logout", status_code=204)
async def logout(token: AccessToken, db: DB) -> Response:
    await run_in_threadpool(UsersRepository(db).revoke_access, digest(token))
    return Response(status_code=204)


@router.get("/users/me")
async def profile(user: CurrentUser) -> UserView:
    return UserView.model_validate(user)
