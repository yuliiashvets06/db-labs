"""Робота з БД: підключення SQLAlchemy, транзакції, переклад помилок PostgreSQL.

Кожна операція застосунку виконується в межах однієї транзакції
(контекстний менеджер transaction): або всі зміни фіксуються, або,
у разі будь-якої помилки, відкочуються. Тригери синхронізації кешу
з ЛР4 спрацьовують саме в момент фіксації транзакції.
"""
import os
from contextlib import contextmanager

from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql+psycopg2://root:password@localhost:5435/football")

engine = create_engine(DATABASE_URL, pool_pre_ping=True)


class AppError(Exception):
    """Помилка, повідомлення якої можна показати користувачеві."""


# Зрозумілі повідомлення для порушень декларативних обмежень (ЛР2)
CONSTRAINT_MESSAGES = {
    "team_name_uq": "Команда з такою назвою вже існує.",
    "team_last_place_uq": "Це місце в таблиці минулого сезону вже зайняте іншою командою.",
    "team_last_place_ck": "Місце в таблиці минулого сезону має бути від 1 до 16.",
    "stadium_name_city_uq": "Стадіон з такою назвою в цьому місті вже існує.",
    "stadium_capacity_ck": "Місткість стадіону має бути додатною.",
    "player_team_number_uq": "Цей ігровий номер у команді вже зайнятий.",
    "player_number_ck": "Ігровий номер має бути від 1 до 99.",
    "player_position_ck": "Недопустиме амплуа гравця.",
    "player_birth_date_ck": "Некоректна дата народження.",
    "match_teams_differ_ck": "Команда не може грати сама з собою.",
    "match_score_ck": "Рахунок не може бути від'ємним.",
    "match_score_both_ck": "Рахунок має бути вказаний для обох команд.",
    "match_price_ck": "Ціна квитка має бути додатною.",
    "match_one_per_day_ex": "Одна з команд уже має матч цього дня: в один день команда "
                            "бере участь лише в одному змаганні.",
    "goal_match_player_fk": "Гол може забити лише гравець, який брав участь у матчі.",
    "goal_minute_ck": "Хвилина голу має бути від 1 до 130.",
    # заборона видалення записів, на які є посилання (ON DELETE RESTRICT)
    "player_team_id_fkey": "Команду не можна видалити, поки в ній є гравці.",
    "match_home_team_id_fkey": "Команду не можна видалити, поки вона має матчі.",
    "match_away_team_id_fkey": "Команду не можна видалити, поки вона має матчі.",
    "match_stadium_id_fkey": "Стадіон не можна видалити, поки на ньому заплановано або зіграно матчі.",
    "match_player_player_id_fkey": "Гравця не можна видалити: він брав участь у матчах.",
}


def translate_error(err: DBAPIError) -> AppError:
    """Перетворює помилку драйвера на повідомлення для користувача."""
    orig = getattr(err, "orig", None)
    diag = getattr(orig, "diag", None)
    constraint = getattr(diag, "constraint_name", None)
    message = getattr(diag, "message_primary", None) or str(orig or err)
    code = getattr(orig, "pgcode", None)

    if constraint in CONSTRAINT_MESSAGES:
        return AppError(CONSTRAINT_MESSAGES[constraint])
    if code == "P0001":            # RAISE EXCEPTION у тригерах і процедурах (ЛР4)
        return AppError(message)
    if code == "23503":
        return AppError("Операцію відхилено: запис пов'язаний з іншими даними.")
    if code == "23505":
        return AppError("Такий запис уже існує.")
    if code and code.startswith("23"):
        return AppError("Дані не відповідають обмеженням бази даних: " + message)
    if code and code.startswith("08"):
        return AppError("Немає з'єднання з базою даних.")
    return AppError("Помилка бази даних: " + message)


class Tx:
    """Обгортка над з'єднанням у межах однієї транзакції."""

    def __init__(self, conn):
        self.conn = conn

    def all(self, sql: str, **params) -> list:
        return [dict(row) for row in self.conn.execute(text(sql), params).mappings()]

    def one(self, sql: str, **params):
        rows = self.all(sql, **params)
        return rows[0] if rows else None

    def scalar(self, sql: str, **params):
        return self.conn.execute(text(sql), params).scalar()

    def run(self, sql: str, **params) -> None:
        self.conn.execute(text(sql), params)


@contextmanager
def transaction():
    """BEGIN … COMMIT; при будь-якому винятку — ROLLBACK."""
    try:
        with engine.begin() as conn:
            yield Tx(conn)
    except DBAPIError as err:
        raise translate_error(err) from err
