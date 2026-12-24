# План «Дрёма»

Telegram-бот @drema_baby_bot + Telegram Mini App «Дрёма» — дневник сна и ухода за малышом.
Стек: Python 3.12, aiogram 3, FastAPI, PostgreSQL + SQLAlchemy 2 + Alembic, APScheduler,
React + Vite + TypeScript, @telegram-apps/sdk, Recharts, WeasyPrint, docker compose.

Статус: ✅ сделано · 🟡 частично · ⏳ точка расширения

## Этапы

### 1) Модель данных и онбординг ✅
- `backend/app/models.py`, миграция `backend/alembic/versions/0001_initial.py`.
- Таблицы: users, children (дневник = ребёнок), memberships (участники + их настройки уведомлений),
  invites, sleep_sessions, night_wakings, care_events, growth_records, teeth, notes, special_days,
  day_ratings, notifications (очередь в БД), subscriptions, referrals.
- Онбординг: `backend/app/bot/handlers/onboarding.py` (10 шагов из ТЗ).

**Проверить вручную:** `docker compose up`, написать боту `/start`, пройти все шаги:
имя → пол → дата (ввести `31.02.2024` — бот переспросит) → цели (мультивыбор) → город
(`Казань` → Europe/Moscow; `Урюпинск-123` → выбор UTC) → отбой → подъём → «Всё готово»
с расчётом первого сна. Проверить закреплённое сообщение.

### 2) Отметки сна ✅
- `bot/handlers/sleep.py`, `bot/keyboards.py`, `services/sleep_service.py`, `core/classify.py`,
  `services/pin.py`.
- Дневная/ночная клавиатура, «Укладываем», inline «5/10/15/30 мин назад», «Своё время», «Отменить»,
  «Дописать несколько сразу», «Это был вечерний сон», «Это уже утро», итог дня при засыпании на ночь,
  утреннее сообщение с опросом, закреп с живым статусом.

**Проверить вручную:** нажать «Укладываем» → «Уснул» (бот покажет длительность засыпания) →
«10 мин назад» → «Проснулся». Вечером (после обычного отбоя) нажать «Уснул» — должен прийти итог дня
и ночная клавиатура. «Просыпался на пару минут», «Проснулся» → «Снова уснул». Закреп обновляется.

### 3) Текстовый парсер + тесты ✅
- `core/parser.py`, `tests/test_parser.py`, обработчик `bot/handlers/text_input.py`.

**Проверить вручную:** написать боту `уснул в 14:20`, `проснулся 10 минут назад`, `спал с 13 до 14:30`,
`уснула в 8` (вечером — бот спросит «08:00 или 20:00?»). Несколько строк сразу — запишет все.

### 4) Нормы, личное окно, «Когда укладывать», подсказки, тихие часы, утро + тесты ✅
- `data/norms.yaml`, `core/norms.py`, `core/stats.py`, `core/schedule.py`, `core/hints.py`,
  `bot/scheduler.py`, тесты `test_norms.py`, `test_stats.py`, `test_schedule.py`, `test_hints.py`.

**Проверить вручную:** кнопка «Когда укладывать»; в «Настройки → Что присылает бот» поменять
«за 15 минут» на «за 5»; включить тихие часы 23–6 и проверить, что ночью подсказки не приходят.

### 5) Семья и несколько детей ✅
- `bot/handlers/family.py`, `services/family.py`, API `routes/family.py`.

**Проверить вручную:** «Настройки → Семья → Пригласить» — открыть ссылку со второго аккаунта.
Отметка со второго аккаунта приходит первому тихим сообщением. «Выйти из дневника» спрашивает
подтверждение. «Настройки → Добавить ребёнка», переключение `/child`.

### 6) Mini App: Сон и Статистика, seed_demo.py ✅
- `webapp/src/pages/SleepPage.tsx`, `StatsPage.tsx`, `components/charts/*`, API `routes/sleep.py`,
  `routes/stats.py`, `backend/seed_demo.py`, `app/demo/generator.py`, `tests/test_demo_profile.py`.

**Проверить вручную:** `docker compose exec api python seed_demo.py --user-id <ваш TG id>`,
открыть Mini App → «Статистика»: все 11 блоков заполнены, выводы «Сна хватает», «Окна верные, ~1 ч 37 мин».
Локально без Telegram: `DEV_AUTH_USER_ID=1` + `python seed_demo.py --user-id 1`, открыть http://localhost:8080.

### 7) Уход, Развитие, журнал, прошлые дни, особые дни, настройки ✅
- `routes/care.py`, `routes/development.py`, `routes/album.py`, `routes/children.py`, страницы
  `CarePage`, `DevelopmentPage`, `SettingsPage`, `PastDaysPage`, импорт CSV.

**Проверить вручную:** «Уход» → «Левая грудь» (таймер) → «Стоп»; «Подгузник: мокрый»; «Развитие» →
отметить зубик, добавить рост/вес — график; «Настройки → Прошлые дни» → импорт `docs/sample_import.csv`.

### 8) Альбом, Для мамы, «Что умеет бот», PDF ✅
- `AlbumPage`, `MomPage`, `FeaturesPage`, `services/pdf.py`, `templates/report.html`.

**Проверить вручную:** «Статистика → Выгрузить файлом» — бот присылает PDF за 30 дней в чат
(и файл скачивается в браузере при локальном запуске).

### 9) Подписка Stars и рефералы ✅
- `services/subscription.py`, `bot/handlers/payments.py`, `routes/subscription.py`, цены в `config`.

**Проверить вручную:** «Оплатить» → счёт в Stars (в тестовой среде Telegram); после оплаты дата
доступа продлевается. Ссылка «Пригласить подругу» → новая пользовательница проходит онбординг →
пригласившей +3 дня.

## Позже (точки расширения) ⏳
- Голосовой ввод: `services/voice.py` (`transcribe()` → тот же `core/parser.py`), обработчик голосовых
  в боте уже отвечает «скоро».
- AI-разбор: `services/ai_insights.py` — `build_analysis_payload()` собирает данные для внешнего сервиса,
  протокол `InsightProvider`.
