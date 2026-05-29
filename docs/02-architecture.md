# MarketMonitoring — Архитектура (MVP)

> Документ описывает архитектуру компонентов, схему БД и структуру репозитория для MVP. Стек зафиксирован в [01-feature-plan.md](./01-feature-plan.md).

---

## 1. Компонентная схема

```mermaid
flowchart LR
    User([Пользователь])
    TG[Telegram]
    Bot[aiogram bot]
    API[FastAPI]
    Sched[APScheduler<br/>worker]
    DB[(PostgreSQL)]
    MiniApp[React Mini App<br/>VPS + Caddy]
    Landing[Astro Landing<br/>Vercel]
    WB[(WB endpoints)]
    Sentry((Sentry))

    User -->|сообщения,<br/>пересылка ссылок| TG
    User -->|переход| Landing
    Landing -->|кнопка<br/>Open in TG| TG
    TG <-->|long polling| Bot
    User -->|открывает| MiniApp
    MiniApp -->|HTTPS + initData| API
    Bot --> DB
    API --> DB
    Sched --> DB
    Sched -->|cards/detail,<br/>price-history| WB
    Bot -->|push| TG
    Bot -.->|errors| Sentry
    API -.->|errors| Sentry
    Sched -.->|errors| Sentry

    subgraph VPS[1 VPS в РФ — docker-compose]
        Bot
        API
        Sched
        DB
        MiniApp
    end
```

**Ключевое:** один процесс на бэке (`bot + api + scheduler` в одном asyncio-loop), один Postgres рядом. Это минимум подвижных частей. Когда нагрузка на scheduler начнёт мешать обработке сообщений — выносим scheduler в отдельный контейнер, схема БД меняться при этом не будет.

---

## 2. Основные сценарии (data flow)

### 2.1. Добавление товара (пересылка ссылки)

```
1. User делится товаром из WB → пересылает в наш бот
2. Bot получает message с text + entities[type=url]
3. Bot.parseWbLink() → артикул
4. Если артикул валидный:
   a. WB.fetchCard(article) → имя, фото, текущая цена, наличие
   b. WB.fetchHistory(article) → массив исторических точек
   c. DB upsert products(article, ...) + bulk insert price_history
   d. DB insert subscriptions(user_id, article)
5. Bot.reply("✅ Добавил «<имя>», сейчас <цена>. Слежу.")
```

### 2.2. Периодический опрос цен (worker)

```
Каждые 4 часа (APScheduler):
1. SELECT products WHERE last_checked_at < NOW() - 4h
   ORDER BY last_checked_at NULLS FIRST
   LIMIT 100   ← batch_size
2. WB.fetchCard(articles) — один запрос на 100 артикулов
3. Для каждого товара:
   a. UPDATE products SET last_price, last_in_stock, last_checked_at
   b. INSERT price_history (только если цена/наличие изменились)
   c. Сравниваем с правилами уведомлений → если триггер, шлём
4. Sleep 2-3 сек между батчами (rate limit)
```

### 2.3. Mini App: загрузка дашборда

```
1. User открывает mini app → Telegram передаёт initData (HMAC-подписан)
2. MiniApp → GET /api/dashboard, header: Authorization: tma <initData>
3. API.verifyInitData(initData, BOT_TOKEN) → user_id
4. API.getDashboard(user_id):
   - SELECT subscriptions JOIN products
   - агрегаты для метрики "сэкономлено"
5. Response → React рендерит карточки + графики (Recharts)
```

### 2.4. Mini App: график цены товара

```
GET /api/products/{article}/history?range=90d
→ SELECT FROM price_history WHERE product_id = $1 AND observed_at > $2
→ JSON массив точек → Recharts
```

### 2.5. Реферальный онбординг

```
1. Друг открывает t.me/<bot>?start=ref_<inviter_id>
2. Bot.handler /start parse_args:
   a. Если пользователь новый → INSERT users(referred_by = inviter_id)
   b. Если уже зарегистрирован → игнорируем referral (защита от смены инвайтера)
3. Bot отправляет приветствие + упоминание инвайтера
4. Когда новый юзер делает первое INSERT в subscriptions:
   a. Триггер (или сервисный код): если referred_by IS NOT NULL и это первая подписка
   b. UPDATE users SET slot_bonus = slot_bonus + 5 WHERE telegram_id = referred_by
   c. Bot шлёт инвайтеру: "✅ @username присоединился, тебе +5 слотов"
```

### 2.6. Шеринг товара (виральная петля)

```
1. На экране товара mini app → кнопка "Поделиться"
2. MiniApp генерирует ссылку:
   t.me/<bot>?startapp=p_<article>_ref_<myid>
3. Друг открывает → Telegram запускает mini app с start_param = "p_<article>_ref_<myid>"
4. MiniApp.parseStartParam → роутимся на /product/<article>
5. Экран товара с CTA "Добавить к себе":
   a. Если юзер новый — сначала /start через бота, дальше как в 2.5 (referral засчитан)
   b. Если уже есть — POST /api/subscriptions
6. Done. Новый юзер добавил товар + инвайтер получил +5 слотов.
```

### 2.7. Карточка экономии (share достижением)

```
1. На дашборде кнопка "Поделиться"
2. POST /api/share/savings-card → backend генерирует PNG (Pillow):
   "Сэкономил 12 350 ₽ на 18 покупках с @<bot>"
3. Картинка отдаётся в Telegram через sendPhoto от бота → юзер пересылает в любой чат
4. Каждая такая картинка содержит call-to-action со ссылкой на бота
```

---

## 3. Схема БД

```mermaid
erDiagram
    users ||--o{ subscriptions : "имеет"
    products ||--o{ subscriptions : "отслеживается"
    products ||--o{ price_history : "имеет точки"
    subscriptions ||--o{ alerts_log : "генерирует"

    users {
        bigint telegram_id PK
        text username
        text language
        bool notifications_enabled
        bigint referred_by FK
        int slot_bonus
        timestamptz created_at
    }
    products {
        bigint wb_article PK
        text name
        text brand
        text image_url
        int last_price
        bool last_in_stock
        timestamptz last_checked_at
        timestamptz created_at
    }
    subscriptions {
        bigint user_id FK
        bigint product_id FK
        int added_price
        int target_price
        text notify_on
        bool paused
        timestamptz added_at
    }
    price_history {
        bigint product_id FK
        timestamptz observed_at
        int price
        bool in_stock
    }
    alerts_log {
        bigint id PK
        bigint user_id FK
        bigint product_id FK
        text alert_type
        int triggered_price
        timestamptz sent_at
    }
```

### 3.1. Таблицы

**`users`** — пользователи бота
```sql
CREATE TABLE users (
    telegram_id           BIGINT PRIMARY KEY,
    username              TEXT,
    language              TEXT DEFAULT 'ru',
    notifications_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    referred_by           BIGINT REFERENCES users(telegram_id) ON DELETE SET NULL,
    slot_bonus            INTEGER NOT NULL DEFAULT 0,  -- +N к базовому лимиту за рефералов
    created_at            TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_users_referred_by ON users (referred_by);
```

**`products`** — товары (по одному на артикул, шарятся между юзерами)
```sql
CREATE TABLE products (
    wb_article       BIGINT PRIMARY KEY,
    name             TEXT NOT NULL,
    brand            TEXT,
    image_url        TEXT,
    last_price       INTEGER,         -- в копейках, чтобы без float
    last_in_stock    BOOLEAN,
    last_checked_at  TIMESTAMPTZ,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- для приоритета опроса: что давно не проверяли
CREATE INDEX idx_products_last_checked ON products (last_checked_at NULLS FIRST);
```

**`subscriptions`** — many-to-many (юзер ↔ товар)
```sql
CREATE TABLE subscriptions (
    user_id       BIGINT REFERENCES users(telegram_id) ON DELETE CASCADE,
    product_id    BIGINT REFERENCES products(wb_article) ON DELETE CASCADE,
    added_price   INTEGER NOT NULL,         -- зафиксировано в момент добавления
    target_price  INTEGER,                  -- желаемая цена; NULL = шлём на любое падение
    notify_on     TEXT NOT NULL DEFAULT 'any_drop',
                                            -- 'any_drop' | 'drop_5pct' | 'drop_10pct'
                                            -- | 'below_target' | 'back_in_stock'
    paused        BOOLEAN NOT NULL DEFAULT FALSE,
    added_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, product_id)
);

CREATE INDEX idx_subs_product ON subscriptions (product_id);
```

**`price_history`** — time-series, главная по объёму таблица
```sql
CREATE TABLE price_history (
    product_id   BIGINT NOT NULL REFERENCES products(wb_article) ON DELETE CASCADE,
    observed_at  TIMESTAMPTZ NOT NULL,
    price        INTEGER NOT NULL,         -- в копейках
    in_stock     BOOLEAN NOT NULL,
    PRIMARY KEY (product_id, observed_at)
);

-- запросы всегда вида "последние N точек товара" → индекс по PK уже работает
-- (PRIMARY KEY = автоматически btree(product_id, observed_at))
```

> **Оптимизация:** записываем только когда цена/наличие изменились (не делаем точку каждые 4 часа, если ничего не меняется). Это резко режет объём.
>
> **Когда переезжать на Timescale:** при росте >50M строк или замедлении агрегатов. Drop-in миграция: `CREATE EXTENSION timescaledb; SELECT create_hypertable('price_history', 'observed_at');`.

**`alerts_log`** — лог отправленных уведомлений (защита от дублей)
```sql
CREATE TABLE alerts_log (
    id              BIGSERIAL PRIMARY KEY,
    user_id         BIGINT NOT NULL,
    product_id      BIGINT NOT NULL,
    alert_type      TEXT NOT NULL,         -- 'price_drop' | 'back_in_stock'
    triggered_price INTEGER NOT NULL,
    sent_at         TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_alerts_user_product ON alerts_log (user_id, product_id, sent_at DESC);
```

### 3.2. Что не делаем в MVP-схеме

- категории/папки — Phase 2 (новая таблица `folders` + FK в `subscriptions`)
- история размеров/вариантов — Phase 2
- партиционирование `price_history` — не нужно, пока строк < 10M
- отдельная таблица `referrals` — пока хватает `users.referred_by`, агрегаты считаем по COUNT

---

## 4. Структура репозитория

Монорепо: один проект, один разработчик, атомарные изменения фронт+бэк, один CI.

```
MarketMonitoring/
├── apps/
│   ├── backend/                  # Python: bot + API + worker
│   │   ├── pyproject.toml
│   │   ├── src/marketmon/
│   │   │   ├── bot/              # aiogram handlers
│   │   │   │   ├── handlers/
│   │   │   │   ├── keyboards.py
│   │   │   │   └── main.py
│   │   │   ├── api/              # FastAPI
│   │   │   │   ├── routes/
│   │   │   │   ├── deps.py       # initData verify
│   │   │   │   └── main.py
│   │   │   ├── worker/           # APScheduler jobs
│   │   │   │   ├── jobs.py
│   │   │   │   └── runner.py
│   │   │   ├── wb/               # клиент WB endpoints
│   │   │   │   ├── client.py
│   │   │   │   ├── history.py
│   │   │   │   └── parser.py     # ссылка/артикул → артикул
│   │   │   ├── db/
│   │   │   │   ├── models.py     # SQLAlchemy
│   │   │   │   ├── session.py
│   │   │   │   └── migrations/   # alembic
│   │   │   ├── services/         # бизнес-логика
│   │   │   ├── config.py
│   │   │   └── app.py            # entrypoint: bot+api+worker
│   │   ├── tests/
│   │   └── Dockerfile
│   ├── miniapp/                  # React mini app, prod build отдаётся с VPS
│   │   ├── package.json
│   │   ├── vite.config.ts
│   │   ├── Dockerfile
│   │   ├── nginx.conf
│   │   ├── tailwind.config.ts
│   │   └── src/
│   │       ├── api/              # client для FastAPI
│   │       ├── components/
│   │       ├── pages/
│   │       │   ├── Dashboard.tsx
│   │       │   ├── ProductList.tsx
│   │       │   └── ProductDetail.tsx
│   │       ├── hooks/
│   │       └── main.tsx
│   └── landing/                  # Astro
│       ├── package.json
│       ├── astro.config.mjs
│       ├── vercel.json
│       └── src/
│           ├── pages/
│           └── components/
├── docs/
│   ├── 01-feature-plan.md
│   └── 02-architecture.md        # этот файл
├── infra/
│   ├── docker-compose.yml        # prod: postgres + backend + miniapp + caddy
│   ├── docker-compose.dev.yml    # dev: только postgres
│   └── .env.example
├── .github/workflows/
│   ├── backend.yml               # lint + test + build image + deploy
│   ├── miniapp.yml               # typecheck + build
│   └── landing.yml               # build лэндинга
├── .gitignore
├── README.md
└── Makefile                      # удобные команды: make dev, make test, make deploy
```

**Почему так:**
- `apps/backend` — один пакет `marketmon`, внутри логическая разбивка (bot/api/worker/wb/db). Один процесс собирает их в `app.py`.
- `apps/miniapp` собирается в статический nginx-контейнер и отдаётся Caddy с того же домена, что и API.
- `apps/landing` независим и деплоится на Vercel.
- `infra/` — всё про деплой: compose-файлы, env шаблоны.
- Когда понадобятся shared TS-типы между miniapp и landing — можно добавить `packages/shared-types/`.

---

## 5. Деплой

**Backend + Mini App (VPS):**
```
GitHub push to main
  → на VPS: git pull --ff-only
  → docker compose up -d --build
  → Caddy отдаёт Mini App на корне домена и прокидывает /api/* в backend
```

**Лэндинг (Vercel):**
- Отдельный проект на Vercel, связан с папкой `apps/landing/`
- Auto-deploy на push в main
- Preview-деплой на каждый PR

**Telegram настройки (вручную, один раз):**
- `@BotFather` → создать бота, получить токен
- `/setmenubutton` → URL → ссылка на VPS-домен mini app (`https://app.droppy.ru`)
- `/setdomain` → домен mini app для авторизации
- `/setdescription`, `/setabouttext` — текст бота

---

## 6. Безопасность и эксплуатация

**Аутентификация mini app → API:** Telegram отдаёт `initData` подписанные HMAC-SHA256 с использованием bot token. Бэкенд верифицирует подпись и проверяет `auth_date` (например, не старше 24 часов). Никаких отдельных JWT — Telegram сам гарантирует identity.

**Секреты:** `BOT_TOKEN`, `DATABASE_URL`, `SENTRY_DSN` — через `.env` на VPS (не в репо). В GitHub — Secrets для CI.

**Бэкап БД:** `pg_dump` каждый день → S3-совместимое хранилище (Selectel S3 / Backblaze B2 ~$0.5/мес).

**Rate limit бота:** Telegram даёт 30 msg/sec на бот, 1 msg/sec на чат. Для MVP с запасом, при росте — очередь отправки.

**WB rate limit:** старт — 1 req/2-3 сек на IP, экспоненциальный backoff на 429. Логируем 429 в Sentry для мониторинга.

---

## 7. Открытые решения, которые принимаем по ходу

| Решение | Когда | Дефолт |
|---|---|---|
| Webhook vs long polling для бота | После выкладки на VPS с публичным IP+SSL | Long polling на старте, webhook когда настроим SSL |
| Сколько worker'ов / какой interval | После замеров на ~100 товарах | 1 worker, interval 4ч, batch 100 |
| Версионирование API | Перед публичным запуском | `/api/v1/...` с первого дня |
| Размер connection pool Postgres | После профилирования | 10 на старт |

---

## 8. Следующие шаги (после фиксации этого документа)

1. Зарегистрировать бота в `@BotFather`, выбрать имя
2. Зарегистрировать домены (для mini app и лэндинга)
3. Поднять VPS, поставить docker + docker-compose
4. Скаффолд репозитория по структуре выше — `apps/backend`, `apps/miniapp`, `apps/landing`, `infra/`
5. Реализация по фичам, по одному коммиту на фичу:
   - feat(backend): hello-world bot + healthcheck
   - feat(backend): WB client + parser
   - feat(backend): добавление товара через бот
   - feat(backend): worker опроса цен
   - feat(backend): API дашборда
   - feat(miniapp): scaffold + auth via initData
   - feat(miniapp): дашборд
   - feat(miniapp): экран товара с графиком
   - feat(landing): scaffold
   - ...
