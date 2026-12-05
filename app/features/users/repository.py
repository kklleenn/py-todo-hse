from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.models import LoginSession, User


class UsersRepository:
    def __init__(self, db: Session):
        self.db = db

    def add_user(self, user: User):
        self.db.add(user)
        try:
            self.db.commit()
        except IntegrityError as error:
            self.db.rollback()
            raise AppError(409, "Логин уже занят") from error

    def find_user(self, login: str):
        return self.db.scalar(select(User).where(User.login == login))

    def issue(self, session: LoginSession, now):
        self.db.execute(
            delete(LoginSession).where(LoginSession.refresh_expires_at <= now)
        )
        self.db.add(session)
        self.db.commit()

    def consume_refresh(self, token_hash: str, now):
        return self.db.execute(
            delete(LoginSession)
            .where(
                LoginSession.refresh_hash == token_hash,
                LoginSession.refresh_expires_at > now,
            )
            .returning(LoginSession.owner_id, LoginSession.refresh_expires_at)
        ).one_or_none()

    def user_for_access(self, token_hash: str, now):
        return self.db.scalar(
            select(User)
            .join(LoginSession, LoginSession.owner_id == User.id)
            .where(
                LoginSession.access_hash == token_hash,
                LoginSession.access_expires_at > now,
            )
        )

    def change_password(self, user: User, new_hash: str):
        user.password_hash = new_hash
        self.db.flush()
        self.db.execute(
            delete(LoginSession).where(LoginSession.owner_id == user.id)
        )
        self.db.commit()

    def revoke_access(self, token_hash: str):
        self.db.execute(
            delete(LoginSession).where(LoginSession.access_hash == token_hash)
        )
        self.db.commit()

    def revoke_refresh(self, token_hash: str):
        self.db.execute(
            delete(LoginSession).where(LoginSession.refresh_hash == token_hash)
        )
        self.db.commit()
