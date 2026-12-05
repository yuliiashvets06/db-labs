"""Зміни даних, передбачені завданням: зміна складу команд і перенесення змагань.

Демонструються також спроби некоректних змін, які відхиляються
правилами ORM (rules.py) або обмеженнями цілісності БД.
"""
from datetime import date

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from models import Match, MatchPlayer, Player, Stadium, Team
from rules import RuleViolation


def _team(session: Session, name: str) -> Team:
    return session.scalars(select(Team).where(Team.name == name)).one()


def _player(session: Session, last_name: str) -> Player:
    return session.scalars(select(Player).where(Player.last_name == last_name)).one()


def transfer_player(session: Session, last_name: str, new_team: str, new_number: int) -> str:
    """Зміна складу команди: перехід гравця до іншої команди."""
    player = _player(session, last_name)
    old_team = player.team.name
    player.team = _team(session, new_team)
    player.shirt_number = new_number
    session.commit()
    return f"{player.full_name}: {old_team} → {player.team.name}, новий номер {player.shirt_number}"


def register_player(session: Session, team: str, last_name: str, first_name: str,
                    birth_date: date, number: int, position: str) -> str:
    """Зміна складу команди: заявка нового гравця."""
    player = Player(team=_team(session, team), last_name=last_name, first_name=first_name,
                    birth_date=birth_date, shirt_number=number, position=position)
    session.add(player)
    session.commit()
    return f"{player.full_name} (№{player.shirt_number}, {player.position}) заявлений за {team}"


def reschedule_match(session: Session, home: str, away: str, new_date: date,
                     new_stadium: str = None) -> str:
    """Перенесення змагання на іншу дату та, за потреби, на інший стадіон."""
    match = session.scalars(
        select(Match).where(Match.home_team == _team(session, home),
                            Match.away_team == _team(session, away))).one()
    before = f"{match.match_date}, {match.stadium.name}, {match.ticket_price} грн"
    match.match_date = new_date
    if new_stadium:
        match.stadium = session.scalars(select(Stadium).where(Stadium.name == new_stadium)).one()
    session.commit()  # перед записом спрацьовують правила з rules.py
    after = f"{match.match_date}, {match.stadium.name}, {match.ticket_price} грн"
    return f"{home} – {away}: {before}  →  {after}"


def try_change(session: Session, description: str, action) -> str:
    """Виконує некоректну зміну й повертає повідомлення про причину відмови."""
    try:
        action()
        session.commit()
        return f"{description}: ЗМІНУ ПРИЙНЯТО (не очікувалося)"
    except RuleViolation as e:
        session.rollback()
        return f"{description}: відхилено правилом ORM — {e}"
    except IntegrityError as e:
        session.rollback()
        return f"{description}: відхилено обмеженням БД — {type(e.orig).__name__}"


def run_changes(session: Session) -> list:
    log = [
        "Перехід гравця:     " + transfer_player(session, "Литвин", "Карпати", 21),
        "Заявка гравця:      " + register_player(session, "Ворскла", "Мельничук", "Остап",
                                                 date(2005, 3, 3), 23, "воротар"),
        "Перенесення матчу:  " + reschedule_match(session, "Ворскла", "Чорноморець",
                                                  date(2026, 11, 29), "НСК «Олімпійський»"),
    ]

    def move_to_busy_day():
        m = session.scalars(select(Match).where(Match.match_date == date(2026, 11, 29))).one()
        m.match_date = date(2026, 8, 1)

    def foreign_player_in_lineup():
        first = session.scalars(select(Match).order_by(Match.match_date, Match.match_id)).first()
        session.add(MatchPlayer(match=first, player=_player(session, "Петрів")))

    def duplicate_number():
        session.add(Player(team=_team(session, "Карпати"), last_name="Тест", first_name="Тест",
                           birth_date=date(2000, 1, 1), shirt_number=17, position="нападник"))

    log += [
        try_change(session, "Перенесення на 2026-08-01", move_to_busy_day),
        try_change(session, "Гравець «Карпат» у складі на матч Шахтар – Ворскла", foreign_player_in_lineup),
        try_change(session, "Другий гравець з №17 у «Карпатах»", duplicate_number),
    ]
    return log
