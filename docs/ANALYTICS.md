# Droppy Analytics

MVP-аналитика хранится в Postgres в таблице `analytics_events`.
Она нужна, чтобы руками смотреть воронку, активность и retention без внешних
трекеров.

## Events

Пишем только технические события:

- `bot_start` — пользователь запустил бота.
- `miniapp_open` — Mini App сделал authenticated `/me`.
- `product_add` — пользователь успешно добавил товар.
- `target_set` — пользователь изменил целевую цену.
- `product_delete` — пользователь удалил товар из отслеживания.
- `account_delete` — удаление аккаунта, без `user_id`.

Не пишем сырые сообщения, WB-ссылки, Telegram `initData`, токены и другие
секреты. При удалении аккаунта персональные события пользователя удаляются.

## Яндекс Метрика

Mini App поддерживает Яндекс Метрику через build-time переменную
`VITE_YANDEX_METRIKA_ID`. Production-счетчик Droppy:

```env
YANDEX_METRIKA_ID=109760249
```

`infra/docker-compose.yml` прокидывает значение в сборку Mini App. Если
переменная не задана, Docker production-сборка использует `109760249`.
В локальном Vite без `VITE_YANDEX_METRIKA_ID` внешний скрипт Метрики не
загружается.

Сейчас в Метрику отправляются:

- инициализация счетчика при первом открытии Mini App;
- SPA-просмотры маршрутов `/`, `/profile`, `/settings`, `/products/:id`;
- JavaScript-цели Mini App после успешного API-ответа: `product_add`,
  `target_set`, `product_delete`.

Telegram-бот сам по себе не исполняет JS-счетчик, поэтому события из чата
остаются в `analytics_events`. Если нужно видеть bot-only события в Яндекс
Метрике, добавляй отдельную серверную интеграцию через официальный API
Метрики/офлайн-конверсии после выбора схемы идентификаторов и OAuth-доступа.

## VPS Reports

После деплоя скрипт доступен в репозитории:

```sh
/opt/droppy/infra/scripts/analytics-report.sh weekly 7
/opt/droppy/infra/scripts/analytics-report.sh daily 14
/opt/droppy/infra/scripts/analytics-report.sh funnel 7
/opt/droppy/infra/scripts/analytics-report.sh retention
/opt/droppy/infra/scripts/analytics-report.sh events
```

Рекомендуемые короткие команды на VPS:

```sh
ln -sf /opt/droppy/infra/scripts/analytics-report.sh /usr/local/bin/droppy-analytics
cat >/usr/local/bin/droppy-analytics-weekly <<'SH'
#!/bin/sh
exec /usr/local/bin/droppy-analytics weekly 7
SH
cat >/usr/local/bin/droppy-analytics-daily <<'SH'
#!/bin/sh
exec /usr/local/bin/droppy-analytics daily 14
SH
chmod +x /usr/local/bin/droppy-analytics /usr/local/bin/droppy-analytics-weekly /usr/local/bin/droppy-analytics-daily
```

## Codex Automation Prompt

Используй этот промпт для weekly-автоматизации Codex:

```text
Подключись к VPS Droppy через SSH alias `droppy`.
Запусти `ssh droppy /usr/local/bin/droppy-analytics-weekly`.
Сформируй короткий отчет на русском:
- активные и новые пользователи;
- воронка bot_start -> miniapp_open -> product_add -> target_set;
- удаленные товары и account_delete, если есть;
- retention, если уже есть ненулевая неделя 1+;
- 2-3 практических вывода, что улучшать дальше.
Не показывай сырые user_id без необходимости. Не меняй данные на сервере.
```

Для ручного запроса в чате достаточно написать: `дай аналитику Droppy за неделю`.
