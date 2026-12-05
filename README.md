# Приложение для управления задачами (To-Do App)

Приложение, где пользователи могут создавать, редактировать
и удалять задачи, а также сортировать их по категориям или статусу.

## Инфраструктура

Docker Compose запускает FastAPI и PostgreSQL. При старте приложения
Alembic применяет миграцию. PostgreSQL хранит данные в именованном томе

Скопировать `.env.example` в `.env` и заполнить поля где упоминается `example`

```bash
make todo-run
make ps
make todo-stop
```

Проверка запуска по адресу <http://127.0.0.1:5050/health>
Swagger доступен на <http://127.0.0.1:5050/docs>

Логи пишутся в `out/logs/`. При остановке через `make todo-stop` сохраняются последние логи

## Сервисы

### Пользователи

Можно создать аккаунт, войти, посмотреть свой профиль и сменить пароль

В Swagger сначала выполнить регистрацию `POST /api/v1/auth/register`, потом `POST /api/v1/auth/login`
После входа придет `access_token` и `refresh_token`
Вставить `access_token` в Authorize и выполнить `GET /api/v1/users/me`

Для обновления токенов отправить `refresh_token` в `POST /api/v1/auth/refresh`
Для смены пароля выполнить `POST /api/v1/auth/change-password`
После смены пароля нужно войти заново
