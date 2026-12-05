"""Підключення до БД.

За замовчуванням використовується SQLite-файл football.db у папці проєкту
(нічого додатково встановлювати не треба). Щоб працювати з PostgreSQL
з ЛР2, задайте змінну середовища DATABASE_URL, наприклад:
    postgresql+psycopg2://postgres:foo@localhost:5434/postgres
"""
import os
import warnings

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///football.db")

# SQLite не має типу DECIMAL; для навчальних грошових сум це прийнятно
warnings.filterwarnings("ignore", message=".*does \\*not\\* support Decimal objects natively.*")

engine = create_engine(DATABASE_URL, echo=False)


@event.listens_for(Engine, "connect")
def _sqlite_foreign_keys(dbapi_connection, connection_record):
    """SQLite перевіряє зовнішні ключі лише після PRAGMA foreign_keys = ON."""
    if DATABASE_URL.startswith("sqlite"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys = ON")
        cursor.close()
