# ЛР4. Варіант 12 — REST API до PostgreSQL через nginx + memcached

Кешування даних БД «Першість країни з футболу» в memcached, REST API на nginx,
тригери синхронізації кешу, тригери цілісності та збережені процедури.
Проєкт побудовано на основі `lab4_docker_sample`.

## Склад стеку

| Сервіс | Образ | Порт на хості |
|---|---|---|
| `postgres_db` | postgres:17 + pgmemcache | 5435 |
| `memcached` | memcached:1.6-alpine | 11212 |
| `nginx` | nginx:1.27-alpine | 8088 |
| `adminer` | adminer | 8080 |

## Файли

| Файл | Призначення |
|---|---|
| `postgres/schema.sql` | БД `football`, таблиці й декларативні обмеження (з ЛР2), розширення pgmemcache |
| `postgres/procedures.sql` | тригери цілісності, збережені процедури, функції 7 запитів |
| `postgres/cache.sql` | JSON-ресурси, операції з кешем, тригери синхронізації |
| `postgres/data.sql` | тестові дані (з ЛР2) і початкове заповнення кешу |
| `postgres/scripts/*.sql` | сценарії перевірки (монтуються в контейнер як `/pg`) |
| `nginx/custom.conf` | маршрути `/api/...` → memcached |
| `nginx/index.html` | вебсторінка, що використовує REST API |

## Запуск

Потрібен Docker Desktop (або Docker Engine з плагіном compose).

```bash
compose.bat          # Windows
./compose.sh         # Linux / macOS
```

Перший запуск збирає образ PostgreSQL з pgmemcache (1–2 хв). Скрипти з
`postgres/*.sql` виконуються автоматично лише при першому створенні тому
`pgdata`; `compose.bat` щоразу видаляє том, тож БД і кеш створюються наново.

## REST API (GET)

| URL | Ресурс |
|---|---|
| http://localhost:8088/api/teams | список команд |
| http://localhost:8088/api/teams/1 | команда: склад і розклад змагань |
| http://localhost:8088/api/matches | розклад і результати матчів |
| http://localhost:8088/api/matches/7 | матч: склад, голи, ціна квитка |
| http://localhost:8088/api/standings | турнірна таблиця |
| http://localhost:8088/api/top-scorers | бомбардири |
| http://localhost:8088/ | вебсторінка |

```bash
curl -i http://localhost:8088/api/standings     # заголовок X-Cache: memcached
curl -i http://localhost:8088/api/teams/99      # 404, X-Cache: miss
```

## Перевірка тригерів і процедур

```bash
psql.bat             # або ./psql.sh — psql у контейнері, БД football
```

```
\i /pg/1_cache_get.sql          -- вміст кешу (memcache_get)
\i /pg/2_sync_test.sql          -- синхронізація: COMMIT, ROLLBACK, INSERT/DELETE, дедуплікація
\i /pg/3_integrity_test.sql     -- тригери цілісності (усі дії мають бути відхилені)
\i /pg/4_procedures_test.sql    -- процедури transfer_player, reschedule_match, ... (стан відновлюється)
\i /pg/5_queries.sql            -- 7 запитів варіанта як збережені функції
\i /pg/6_benchmark.sql          -- побудова JSON у БД vs читання з memcached
```

Після `2_sync_test.sql` або `4_procedures_test.sql` можна оновити сторінку
http://localhost:8088/ і побачити, що nginx уже віддає змінені дані.
