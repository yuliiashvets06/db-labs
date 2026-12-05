"""Перевірка даних, що вводяться, відповідно до правил предметної області.

Перевірки застосунку доповнюють обмеження БД: вони не дають надіслати
в базу явно некоректні значення й повертають усі помилки форми одразу.
Остаточну цілісність гарантують обмеження й тригери самої БД.
"""
import re
from datetime import date

POSITIONS = ("воротар", "захисник", "півзахисник", "нападник")

NAME_RE = re.compile(r"^[A-Za-zА-ЩЬЮЯҐЄІЇа-щьюяґєії'’ .-]+$")
TITLE_RE = re.compile(r"^[0-9A-Za-zА-ЩЬЮЯҐЄІЇа-щьюяґєії'’«»\"() .,-]+$")

MIN_PLAYER_AGE, MAX_PLAYER_AGE = 15, 45
SEASON_FIRST, SEASON_LAST = date(2026, 7, 1), date(2027, 6, 30)


class ValidationError(Exception):
    """Сукупність помилок форми."""

    def __init__(self, errors):
        self.errors = list(errors)
        super().__init__("; ".join(self.errors))


class Form:
    """Зчитує поля форми й накопичує помилки перевірки."""

    def __init__(self, data):
        self.data = data          # dict-подібний об'єкт: поле -> рядок
        self.errors = []

    def _raw(self, field):
        value = self.data.get(field)
        return value.strip() if isinstance(value, str) else value

    def text(self, field, label, min_len=1, max_len=100, pattern=None, required=True):
        value = self._raw(field) or ""
        value = re.sub(r"\s+", " ", value)
        if not value:
            if required:
                self.errors.append(f"Поле «{label}» обов'язкове.")
            return None
        if len(value) < min_len:
            self.errors.append(f"Поле «{label}» має містити щонайменше {min_len} символи.")
        elif len(value) > max_len:
            self.errors.append(f"Поле «{label}» має містити не більше {max_len} символів.")
        elif pattern is not None and not pattern.match(value):
            self.errors.append(f"Поле «{label}» містить недопустимі символи.")
        return value

    def integer(self, field, label, lo, hi, required=True):
        raw = self._raw(field)
        if raw in (None, ""):
            if required:
                self.errors.append(f"Поле «{label}» обов'язкове.")
            return None
        if not re.fullmatch(r"-?\d+", raw):
            self.errors.append(f"Поле «{label}» має бути цілим числом.")
            return None
        value = int(raw)
        if not lo <= value <= hi:
            self.errors.append(f"Поле «{label}» має бути в межах від {lo} до {hi}.")
            return None
        return value

    def date(self, field, label, lo=None, hi=None):
        raw = self._raw(field)
        if not raw:
            self.errors.append(f"Поле «{label}» обов'язкове.")
            return None
        try:
            value = date.fromisoformat(raw)
        except ValueError:
            self.errors.append(f"Поле «{label}» має бути датою у форматі РРРР-ММ-ДД.")
            return None
        if lo and value < lo or hi and value > hi:
            self.errors.append(f"Поле «{label}» має бути в межах від {lo} до {hi}.")
            return None
        return value

    def choice(self, field, label, options):
        value = self._raw(field)
        if value not in options:
            self.errors.append(f"Оберіть значення поля «{label}».")
            return None
        return value

    def check(self):
        if self.errors:
            raise ValidationError(self.errors)


def years_between(born, on):
    return on.year - born.year - ((on.month, on.day) < (born.month, born.day))


def team_form(data):
    f = Form(data)
    values = {
        "name": f.text("name", "Назва команди", 2, 100, TITLE_RE),
        "city": f.text("city", "Місто", 2, 100, NAME_RE),
        "coach_name": f.text("coach_name", "Головний тренер", 5, 150, NAME_RE),
        "last_season_place": f.integer("last_season_place", "Місце в минулому сезоні", 1, 16,
                                       required=False),
    }
    if values["coach_name"] and " " not in values["coach_name"]:
        f.errors.append("Вкажіть ім'я та прізвище головного тренера.")
    f.check()
    return values


def stadium_form(data):
    f = Form(data)
    values = {
        "name": f.text("name", "Назва стадіону", 2, 150, TITLE_RE),
        "city": f.text("city", "Місто", 2, 100, NAME_RE),
        "capacity": f.integer("capacity", "Місткість", 500, 150_000),
    }
    f.check()
    return values


def player_form(data, today=None):
    today = today or date.today()
    f = Form(data)
    values = {
        "team_id": f.integer("team_id", "Команда", 1, 2_147_483_647),
        "last_name": f.text("last_name", "Прізвище", 2, 100, NAME_RE),
        "first_name": f.text("first_name", "Ім'я", 2, 100, NAME_RE),
        "birth_date": f.date("birth_date", "Дата народження"),
        "shirt_number": f.integer("shirt_number", "Ігровий номер", 1, 99),
        "position": f.choice("position", "Амплуа", POSITIONS),
    }
    born = values["birth_date"]
    if born:
        age = years_between(born, today)
        if not MIN_PLAYER_AGE <= age <= MAX_PLAYER_AGE:
            f.errors.append(f"Вік гравця має бути від {MIN_PLAYER_AGE} до {MAX_PLAYER_AGE} "
                            f"років (зараз: {age}).")
    f.check()
    return values


def match_form(data, today=None):
    # новий матч можна запланувати лише на сьогодні або пізніше в межах сезону
    first = max(SEASON_FIRST, today or date.today())
    f = Form(data)
    values = {
        "match_date": f.date("match_date", "Дата матчу", first, SEASON_LAST),
        "home_team_id": f.integer("home_team_id", "Господар", 1, 2_147_483_647),
        "away_team_id": f.integer("away_team_id", "Гість", 1, 2_147_483_647),
        "stadium_id": f.integer("stadium_id", "Стадіон", 1, 2_147_483_647),
    }
    if values["home_team_id"] and values["home_team_id"] == values["away_team_id"]:
        f.errors.append("Господар і гість мають бути різними командами.")
    f.check()
    return values


def reschedule_form(data, today=None):
    # перенести матч можна лише на майбутню дату в межах сезону
    first = max(SEASON_FIRST, today or date.today())
    f = Form(data)
    values = {
        "match_date": f.date("match_date", "Нова дата", first, SEASON_LAST),
        "stadium_id": f.integer("stadium_id", "Стадіон", 1, 2_147_483_647),
    }
    f.check()
    return values


def result_form(data):
    f = Form(data)
    values = {
        "home_score": f.integer("home_score", "Голи господарів", 0, 30),
        "away_score": f.integer("away_score", "Голи гостей", 0, 30),
    }
    f.check()
    return values


def goal_form(data):
    f = Form(data)
    values = {
        "player_id": f.integer("player_id", "Автор голу", 1, 2_147_483_647),
        "minute": f.integer("minute", "Хвилина", 1, 130),
    }
    f.check()
    return values


def transfer_form(data):
    f = Form(data)
    values = {
        "team_id": f.integer("team_id", "Нова команда", 1, 2_147_483_647),
        "shirt_number": f.integer("shirt_number", "Новий номер", 1, 99),
    }
    f.check()
    return values
