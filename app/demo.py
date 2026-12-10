import os

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import make_engine
from app.core.errors import AppError
from app.features.users.repository import UsersRepository
from app.features.users.schemas import Registration
from app.features.users.service import UsersService


def main():
    data = Registration(
        first_name="Демо",
        last_name="Пользователь",
        login=os.getenv("DEMO_LOGIN", "hse-py-login"),
        password=os.getenv("DEMO_PASSWORD", "hse-py-pass"),
    )
    engine = make_engine(Settings.from_env().database_url)
    try:
        with Session(engine) as db:
            repository = UsersRepository(db)
            try:
                UsersService(repository).register(data)
            except AppError as error:
                if error.status != 409:
                    raise
                print(f"Аккаунт {data.login} уже существует. Пароль сохранён.")
            else:
                print(f"Создан демонстрационный аккаунт {data.login}.")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
