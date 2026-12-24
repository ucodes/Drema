# Дрёма 🌙 — дневник сна малыша в Telegram

Бот **@drema_baby_bot** + Telegram Mini App «Дрёма»: отметки сна в один тап, прогноз «когда укладывать»,
статистика, уход, развитие, альбом, семейный доступ и подписка за Telegram Stars.

- Спецификация: [PROMPT_drema.md](PROMPT_drema.md)
- План по этапам и что проверить руками: [PLAN.md](PLAN.md)
- Принятые решения: [DECISIONS.md](DECISIONS.md)

## Стек

| Часть | Технологии |
|---|---|
| Бот | Python 3.12, aiogram 3, APScheduler |
| API | FastAPI, SQLAlchemy 2 (async), Alembic, PostgreSQL 16, WeasyPrint (PDF) |
| Mini App | React 18, Vite, TypeScript, @telegram-apps/sdk, Recharts |
| Запуск | docker compose (db, api, bot, webapp/nginx), Caddy на VPS |

```
backend/        app/bot (бот), app/api (REST для Mini App), app/core (нормы, парсер, статистика, прогнозы),
                app/services, app/data/norms.yaml, alembic/, tests/, seed_demo.py
webapp/         React Mini App (nginx раздаёт статику и проксирует /api → api:8000)
deploy/         Caddyfile для VPS
docs/           пример CSV для импорта
```

## 1. Подготовка

1. В [@BotFather](https://t.me/BotFather): `/newbot` → получите токен. `/setprivacy` можно не трогать —
   бот работает в личке.
2. Скопируйте настройки и заполните их:
   ```bash
   cp .env.example .env
   ```
   Обязательно: `BOT_TOKEN`, `BOT_USERNAME`, `WEBAPP_URL` (HTTPS-адрес, см. ниже). `.env` в git не попадает.

## 2. Локальный запуск

Telegram открывает Mini App только по **HTTPS**, поэтому локально нужен туннель к порту `8080` (контейнер webapp).

```bash
# вариант А — cloudflared (без регистрации)
cloudflared tunnel --url http://localhost:8080
# вариант Б — ngrok
ngrok http 8080
```

Полученный адрес (`https://….trycloudflare.com` / `https://….ngrok-free.app`) впишите в `.env` как `WEBAPP_URL`, затем:

```bash
docker compose up --build
```

- `api` сам применяет миграции (`alembic upgrade head`) и слушает `:8000` (`/api/health`).
- `bot` работает long polling — вебхук и публичный адрес для бота не нужны.
- Mini App: `http://localhost:8080` (через туннель — `WEBAPP_URL`).

Напишите боту `/start` и пройдите онбординг. При старте бот сам ставит кнопку меню «Дрёма», если `WEBAPP_URL` — HTTPS.

> Адрес quick-tunnel cloudflared меняется при каждом запуске — обновите `WEBAPP_URL` и перезапустите `bot`:
> `docker compose up -d bot`.

### Кнопка меню через BotFather (вручную)

`/mybots` → ваш бот → **Bot Settings → Menu Button → Configure menu button** → вставьте `WEBAPP_URL` →
название «Дрёма». Для прямой ссылки вида `t.me/drema_baby_bot/app`: `/newapp` → выберите бота → тот же URL.

### Разработка Mini App в браузере, без Telegram

```bash
# в .env: DEBUG=true и DEV_AUTH_USER_ID=<ваш Telegram ID, например 111>
docker compose up -d db api
docker compose exec api python seed_demo.py --user-id 111     # демо-данные «Developer Kid», 30 дней
cd webapp && npm install && npm run dev                         # http://localhost:5173, /api проксируется на :8000
```

`DEV_AUTH_USER_ID` действует **только** при `DEBUG=true`; в проде всегда проверяется подпись `initData`.

### Без Docker (например, на Windows)

Нужны Python 3.12, Node 20+ и PostgreSQL 16 с базой и ролью `drema` (пароль `drema`).

```bash
# в .env: DATABASE_URL=postgresql+asyncpg://drema:drema@localhost:5432/drema, DEBUG=true, DEV_AUTH_USER_ID=111
cd backend
python -m venv .venv && .venv/Scripts/pip install -r requirements-dev.txt   # на Linux/macOS: .venv/bin/...
.venv/Scripts/python -m alembic upgrade head
.venv/Scripts/python seed_demo.py --user-id 111
cd .. && backend/.venv/Scripts/python -m uvicorn --app-dir backend app.api.main:app --port 8000
# во втором терминале
cd webapp && npm install && npm run dev        # http://localhost:5173
```

Бот запускается так же: `python -m app.bot.main` из папки `backend` (нужен настоящий `BOT_TOKEN`).
PDF-отчёт требует системных библиотек Pango/GTK: в Docker-образе они есть, на Windows без них
экспорт отвечает «PDF сейчас недоступен».

## 3. Демо-данные

```bash
docker compose exec api python seed_demo.py --user-id <TG_ID> [--days 30] [--seed 42]
```

Пересоздаёт ребёнка «Developer Kid» (мальчик, ~3 месяца) у указанного пользователя: сны, ночные пробуждения,
кормления, подгузники, рост/вес, заметки, особые дни. Данные детерминированы (`--seed`) и попадают в диапазоны
профиля из спецификации — на них удобно смотреть вкладку «Статистика». Если пользователь ещё не писал боту,
скрипт создаст его запись; чтобы получать уведомления, нажмите `/start` в боте.

## 4. Тесты

```bash
docker compose run --rm api pytest -q
# или локально
cd backend && python -m venv .venv && . .venv/bin/activate && pip install -r requirements-dev.txt && pytest -q
```

Покрыто: текстовый парсер, нормы и корректированный возраст, классификация сна, личные окна и прогноз,
подсказки и тихие часы, статистика, проверка подписи `initData`, диапазоны профиля «Developer Kid».
Тесты чистые — база данных им не нужна.

Проверка типов Mini App: `cd webapp && npx tsc --noEmit`.

## 5. Деплой на VPS (Caddy, автоматический HTTPS)

1. Сервер с Docker, DNS-запись `A` домена → IP сервера, открыты порты 80/443.
2. `git clone …` → `cp .env.example .env`, заполните; `DOMAIN=drema.example.com`,
   `WEBAPP_URL=https://drema.example.com`, `DEBUG=false`, смените `POSTGRES_PASSWORD` (адрес базы compose соберёт сам).
3. Запуск:
   ```bash
   docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
   ```
   Caddy получит сертификат Let's Encrypt и будет проксировать домен в `webapp` (а тот — `/api` в `api`).
   В prod-оверлее порты `api`/`webapp`/`db` наружу не публикуются.
4. Обновить кнопку меню в BotFather на `https://drema.example.com` (или просто перезапустить `bot`).

Бэкап базы:
```bash
docker compose exec db pg_dump -U drema drema | gzip > drema-$(date +%F).sql.gz
```

## 6. Оплата Telegram Stars

Счета выставляются в валюте `XTR` без провайдера — ничего настраивать не нужно. Цены — `PRICE_MONTH_STARS`,
`PRICE_YEAR_STARS`. Автопродления нет: по окончании бот напомнит и предложит продлить. `/paysupport` —
обязательная по правилам Telegram команда для вопросов по оплате.

## 7. Точки расширения

- Голосовые отметки: `app/services/voice.py` (`transcribe()`), подключается в обработчике голосовых сообщений.
- ИИ-инсайты: `app/services/ai_insights.py` — сейчас правила; интерфейс готов под LLM.
- FSM в Redis вместо памяти: `app/bot/main.py`.

## Важно

Подсказки «Дрёмы» — ориентиры на основе общих возрастных норм и ваших записей, **не медицинская рекомендация**.
Тексты в `public/legal/` — шаблоны, замените их перед публичным запуском.
