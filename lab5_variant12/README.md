# ЛР5. Варіант 12 — вебзастосунок «Першість країни з футболу»

Програмний додаток над базою даних з ЛР2–ЛР4: облік команд, гравців, стадіонів,
розкладу й результатів матчів, запити варіанта, REST API з кешу memcached.

Стек: **Python 3.12 · Bottle · SQLAlchemy 2 · uWSGI · nginx · PostgreSQL 17 (pgmemcache) · memcached · Docker**.

## Запуск

Потрібен Docker Desktop (Windows/macOS) або Docker Engine з плагіном compose.

```bash
compose.bat        # Windows
./compose.sh       # Linux / macOS
```

Перший запуск збирає образи (PostgreSQL з pgmemcache, uWSGI) — 2–4 хв.
Застосунок стартує після того, як БД завершить ініціалізацію (healthcheck).

| Адреса | Що це |
|---|---|
| http://localhost:8088/ | вебзастосунок |
| http://localhost:8088/api/standings | REST API з кешу (також `/api/teams`, `/api/matches/7` тощо) |
| http://localhost:8080/ | adminer (сервер `postgres_db`, користувач `root`, пароль `password`, БД `football`) |

`compose.bat` щоразу видаляє том БД, тож база й кеш створюються наново з тестовими даними.

## Структура

```
app/            вебзастосунок
  lab5.py       маршрути Bottle (сторінки й обробники форм)
  repo.py       SQL-запити (SQLAlchemy Core, зв'язані параметри)
  db.py         підключення, транзакції, переклад помилок PostgreSQL
  validators.py перевірка введених даних за правилами предметної області
  ui.py         формування HTML
  static/       стилі
  bottle.ini    конфігурація uWSGI
postgres/       схема (ЛР2), процедури й тригери (ЛР4), кеш (ЛР4), дані
nginx/          nginx: / -> uWSGI, /api/ -> memcached
```

## Можливості

- Команди, гравці, стадіони: додавання, редагування, видалення (з перевіркою зв'язків).
- Перехід гравця до іншої команди — збережена процедура `transfer_player`.
- Матчі: планування (ціна квитка розраховується в БД), перенесення (`reschedule_match`,
  журнал перенесень), внесення результату, складу на матч і голів (`record_match_result`, `add_goal`).
- Сім запитів варіанта з параметрами (сторінка «Запити»).
- Журнали: перенесення змагань і операції з кешем memcached.
- Кожна операція виконується в одній транзакції; помилки показуються зрозумілими повідомленнями.

## Розробка без Docker

```bash
cd app
pip install -r requirements.txt
# БД з контейнера (порт 5435) або власна:
export DATABASE_URL=postgresql+psycopg2://root:password@localhost:5435/football
python lab5.py          # http://localhost:8085
uwsgi --socket 0.0.0.0:8085 --protocol=http -w lab5:app   # перевірка під uWSGI
```
