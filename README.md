# ЛР3. Варіант 12 — БД «Першість країни з футболу» на SQLAlchemy ORM

## Структура

| Файл | Призначення |
|---|---|
| `models.py` | ORM-моделі: `Team`, `Stadium`, `Player`, `Match`, `MatchPlayer`, `Goal` |
| `rules.py` | правила предметної області (подія `before_flush`): автоматична ціна квитка, «одна команда — один матч на день», склад на матч лише з гравців команд матчу |
| `db.py` | підключення до БД (SQLite за замовчуванням або PostgreSQL через `DATABASE_URL`) |
| `seed.py` | створення таблиць і заповнення тестовими даними |
| `queries.py` | 7 запитів з варіанта через ORM |
| `changes.py` | зміна складу команд, перенесення матчу, спроби некоректних змін |
| `main.py` | точка входу: створює БД, заповнює, виконує запити й зміни |

## Залежності

- Python 3.10+
- пакети з `requirements.txt`: `SQLAlchemy>=2.0`, `psycopg2-binary>=2.9` (лише для PostgreSQL)

## Запуск (SQLite — нічого, крім Python, не потрібно)

```bash
python -m venv .venv
# Windows:      .venv\Scripts\activate
# Linux/macOS:  source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

Буде створено файл `football.db` (до архіву не входить; під час кожного запуску БД створюється наново).

## Запуск із PostgreSQL (контейнер з ЛР2)

1. Запустити контейнер ЛР2 (`_create.sh` / `_create.bat`), він слухає порт 5434.
2. Задати адресу БД і запустити:
   ```bash
   # Linux/macOS
   export DATABASE_URL="postgresql+psycopg2://postgres:foo@localhost:5434/postgres"
   # Windows PowerShell
   $env:DATABASE_URL="postgresql+psycopg2://postgres:foo@localhost:5434/postgres"
   python main.py
   ```
   Таблиці створюються в базі `postgres` і не перетинаються з базою `lab2`.
