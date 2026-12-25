# Cinema API

## Быстрый запуск

В папке проекта при запущенном Docker Desktop выполните

```powershell
docker compose up --build
```

[Swagger UI](http://127.0.0.1:8010/docs) откроется после завершения миграций.
Для запуска в фоне добавьте `-d`. Команда `docker compose down` остановит сервисы и сохранит тома.
PostgreSQL, Redis, API, Celery worker и планировщик запускаются вместе.
При первом старте сервис init создаёт ключи в томе cinema_keys и применяет Alembic.
Параметры для Compose можно переопределить в `.env`. Порт задаёт `API_PORT`, по умолчанию 8010.
Для просмотра запросов выполните `docker compose logs -f api`.

## Авторизация

1. В `POST /auth/register` передайте JSON с полями `username`, `name`, `surname`, `address` и `password` (минимум 8 символов).
2. Нажмите Authorize в Swagger и введите логин и пароль. `POST /auth/login` принимает данные формы.
3. Проверьте профиль через `GET /auth/me`. Вне Swagger передавайте `Authorization: Bearer <access_token>`.

Регистрация и вход создают отдельные сессии. Старые адреса `/users/register`, `/users/login` и `/users/get` также работают.
Пароли защищены Argon2. Подписанный и зашифрованный access-токен действует 30 минут.
При каждом запросе с токеном API проверяет срок и наличие сессии. После перехода со старой версии войдите заново.

Refresh-токен хранится в HttpOnly cookie с SameSite=Lax, в базе хранится его SHA-256.
Для HTTPS автоматически включается Secure. За HTTPS-прокси задайте `COOKIE_SECURE=true` и передавайте исходные схему и Host через доверенный прокси.
Для следующих трёх запросов сохраните cookie и передайте заголовок `X-CSRF-Token` со значением cookie `csrf_token`. Его также можно скопировать из заголовка ответа на вход или обновление. При наличии Origin он должен совпадать с адресом API.

- `POST /auth/refresh` выдаёт новый access-токен и заменяет обе cookie. Для следующего запроса используйте новое значение CSRF.
- `POST /auth/logout` завершает текущую сессию.
- `POST /auth/logout-all` завершает все сессии этого пользователя.

Срок сессии задаётся `REFRESH_TOKEN_EXPIRE_DAYS` (30 дней). Celery раз в час удаляет истёкшие записи.
Redis считает попытки входа с одного IP по обоим адресам вместе. По умолчанию разрешены 10 попыток за 60 секунд (`LOGIN_LIMIT`, `LOGIN_WINDOW_SECONDS`), затем API отвечает 429. Если Redis недоступен, вход возвращает 503.

## Каталог

- `GET /movies` — список, `search` ищет подстроку названия без учёта регистра,
  `genre` фильтрует по точному названию жанра. Фильтры можно сочетать.
- `GET /movies/{id}` — карточка фильма или 404.

Поля фильма: `id`, `title`, `description`, `genre`, `year`.
Список публичный, отсортирован по ID, без пагинации.
Для добавления фильма откройте `docker compose exec db psql -U cinema -d cinema` и выполните

```sql
INSERT INTO movies (title, description, genre, year)
VALUES ('Солярис', 'Экспедиция на далёкую планету', 'фантастика', 1972);
```

## Избранное

Все запросы требуют заголовок `Authorization: Bearer <access_token>`.

- `GET /favorites` — фильмы в избранном текущего пользователя.
- `POST /favorites/{movie_id}` — добавить фильм. Возвращает 204, при
  неизвестном ID фильма — 404. Повторное добавление не создаёт дубль.
- `DELETE /favorites/{movie_id}` — убрать фильм из своего списка.
  Если фильма в списке уже нет, ответ тоже 204.

## История просмотров

После авторизации вызовите `POST /history/{movie_id}` с ID из `GET /movies`.
Ответ 204 означает, что просмотр сохранён. Каждый повторный просмотр создаёт отдельную запись.
`GET /history` возвращает ваши просмотры с карточками фильмов и временем, начиная с последнего.

## Запуск без Docker

Установите PostgreSQL и Redis. Создайте базу и заполните `.env.test` по `.env.example`.
`SECRET_KEY` — случайный секрет подписи HS256 длиной не менее 32 символов.
`ENCRYPTION_KEY` — отдельный случайный ключ из 32 байтов в base64url с padding.
Сгенерировать значения можно локально:

```python
import base64
import secrets

print("SECRET_KEY=" + secrets.token_urlsafe(48))
print("ENCRYPTION_KEY=" + base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())
```

В активированном окружении выполните

```powershell
python -m pip install -r requirements-dev.txt
python -m alembic upgrade head
python -m uvicorn src.main:app --reload --port 8010 --no-access-log
```

Alembic поддерживает новую базу и прежние таблицы после SQL-файлов 001–004.
Таблица `user` переименовывается в `users`. Если логины повторяются, устраните дубли перед обновлением.
Для фоновой очистки запустите в отдельных терминалах `python -m celery -A src.tasks:celery_app worker --pool=solo` и `python -m celery -A src.tasks:celery_app beat`.

## Проверка

`python -m pytest -q` запускает тесты на временных базах SQLite.
`python -m ruff check src tests alembic` проверяет код.

## Логирование и защита запросов

Middleware записывает в лог метод, путь, IP-адрес, статус и время выполнения
каждого запроса. Он также считает запросы в памяти приложения.

- `MAINTENANCE_MODE=true` — включить технические работы. API отвечает 503.
- `BLOCKED_IPS=["192.168.1.10"]` — заблокировать указанные IP-адреса.
- `RATE_LIMIT_REQUESTS=100` и `RATE_LIMIT_SECONDS=60` — лимит запросов
  с одного IP. Значение `RATE_LIMIT_REQUESTS=0` выключает ограничение.
- `GET /request-stats` — статистика запросов. Доступна администраторам.
Администраторы задаются через `ADMIN_USER_IDS`, например `[1]`.
Общие счётчики и общий лимит действуют в пределах процесса до его перезапуска.
Маршруты группируются по шаблону, запросы без найденного маршрута — под именем `<unmatched>`.
Административная команда `POST /create/db` удаляет данные и пересоздаёт таблицы. Для обычного обновления используйте Alembic.
