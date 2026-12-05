import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from app.core.domain import now_utc
from app.core.errors import AppError
from app.core.models import LoginSession, User
from app.features.users.repository import UsersRepository
from app.features.users.schemas import Credentials, Registration, Tokens


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def derive(password: str, salt: bytes) -> str:
    return hashlib.scrypt(
        password.encode(), salt=salt, n=2**14, r=8, p=5, dklen=32
    ).hex()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}:{derive(password, salt)}"


def password_matches(password: str, encoded: str) -> bool:
    salt, expected = encoded.split(":")
    return hmac.compare_digest(derive(password, bytes.fromhex(salt)), expected)


# Для неизвестного логина выполняется тот же расчёт, что и при входе.
DUMMY_HASH = "0" * 32 + ":" + "0" * 64


@dataclass(frozen=True)
class IssuedSession:
    tokens: Tokens
    expires_at: datetime


class UsersService:
    def __init__(self, repository: UsersRepository):
        self.repository = repository

    def register(self, data: Registration) -> User:
        user = User(
            **data.model_dump(exclude={"password"}),
            password_hash=hash_password(data.password),
        )
        self.repository.add_user(user)
        return user

    def login(self, data: Credentials) -> IssuedSession:
        user = self.repository.find_user(data.login)
        encoded = user.password_hash if user else DUMMY_HASH
        if not password_matches(data.password, encoded) or user is None:
            raise AppError(401, "Неверный логин или пароль")
        return self.issue_tokens(user.id)

    def issue_tokens(
        self, owner_id: UUID, expires_at: datetime | None = None
    ) -> IssuedSession:
        now = now_utc()
        expires_at = expires_at or now + timedelta(days=7)
        access = secrets.token_urlsafe(32)
        refresh = secrets.token_urlsafe(32)
        self.repository.issue(
            LoginSession(
                owner_id=owner_id,
                access_hash=digest(access),
                refresh_hash=digest(refresh),
                access_expires_at=min(now + timedelta(minutes=15), expires_at),
                refresh_expires_at=expires_at,
            ),
            now,
        )
        return IssuedSession(
            Tokens(access_token=access, refresh_token=refresh), expires_at
        )

    def refresh(
        self, token: str, *, keep_expiry: bool = False
    ) -> IssuedSession:
        session = self.repository.consume_refresh(digest(token), now_utc())
        if session is None:
            raise AppError(401, "Токен обновления истёк или уже использован")
        owner_id, expires_at = session
        return self.issue_tokens(owner_id, expires_at if keep_expiry else None)

    def revoke_refresh(self, token: str) -> None:
        self.repository.revoke_refresh(digest(token))

    def authenticate(self, token: str) -> User:
        user = self.repository.user_for_access(digest(token), now_utc())
        if user is None:
            raise AppError(401, "Войдите в аккаунт")
        return user

    def change_password(self, user: User, current: str, new: str):
        if not password_matches(current, user.password_hash):
            raise AppError(401, "Неверный текущий пароль")
        self.repository.change_password(user, hash_password(new))
