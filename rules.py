"""Правила предметної області, реалізовані засобами ORM.

У ЛР2 ці правила виконували обмеження EXCLUDE та тригери PostgreSQL.
Тут вони працюють на рівні ORM-сесії (подія before_flush), тому
не залежать від СУБД і працюють і з SQLite, і з PostgreSQL:

1. Ціна квитка розраховується автоматично, якщо її не задано явно,
   і перераховується при зміні стадіону або команд матчу.
2. В один день команда бере участь лише в одному змаганні.
3. До складу на матч можна внести лише гравця однієї з двох команд матчу.
"""
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import event, inspect, select
from sqlalchemy.orm import Session

from models import Match, MatchPlayer, Stadium, Team


class RuleViolation(Exception):
    """Порушення правила предметної області."""


def team_price_coef(place):
    """Коефіцієнт за місцем у минулому сезоні: призери 1.5, аутсайдери 0.6, інші 1.0."""
    if place is not None and place <= 3:
        return Decimal("1.5")
    if place is not None and place >= 14:
        return Decimal("0.6")
    return Decimal("1.0")


def calc_ticket_price(stadium: Stadium, home: Team, away: Team) -> Decimal:
    """Базова ціна за місткістю стадіону × середній коефіцієнт команд."""
    if stadium.capacity <= 10_000:
        base = Decimal(100)
    elif stadium.capacity <= 40_000:
        base = Decimal(200)
    else:
        base = Decimal(300)
    coef = (team_price_coef(home.last_season_place) + team_price_coef(away.last_season_place)) / 2
    return (base * coef).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _changed(obj, *attrs) -> bool:
    state = inspect(obj)
    return any(state.attrs[a].history.has_changes() for a in attrs)


def _check_match(session: Session, match: Match) -> None:
    if match.home_team is match.away_team:
        raise RuleViolation("Команда не може грати сама з собою")

    # 1. ціна квитка
    is_new = match in session.new
    if (is_new and match.ticket_price is None) or (
            not is_new and _changed(match, "stadium", "stadium_id", "home_team",
                                    "home_team_id", "away_team", "away_team_id")):
        match.ticket_price = calc_ticket_price(match.stadium, match.home_team, match.away_team)

    # 2. одна команда — один матч на день
    if is_new or _changed(match, "match_date", "home_team", "home_team_id",
                          "away_team", "away_team_id"):
        same_day = set(session.scalars(select(Match).where(Match.match_date == match.match_date)))
        same_day |= {m for m in session.new if isinstance(m, Match) and m.match_date == match.match_date}
        teams = {match.home_team, match.away_team}
        for other in same_day:
            if other is match:
                continue
            busy = teams & {other.home_team, other.away_team}
            if busy:
                names = ", ".join(t.name for t in busy)
                raise RuleViolation(
                    f"{match.match_date}: команда {names} вже має матч цього дня "
                    f"({other.home_team.name} – {other.away_team.name})")


def _check_match_player(entry: MatchPlayer) -> None:
    match, player = entry.match, entry.player
    if player.team not in (match.home_team, match.away_team):
        raise RuleViolation(
            f"Гравець {player.full_name} ({player.team.name}) не належить жодній з команд матчу "
            f"{match.home_team.name} – {match.away_team.name}")


@event.listens_for(Session, "before_flush")
def validate_before_flush(session: Session, flush_context, instances) -> None:
    with session.no_autoflush:
        for obj in list(session.new) + list(session.dirty):
            if isinstance(obj, Match):
                _check_match(session, obj)
            elif isinstance(obj, MatchPlayer) and obj in session.new:
                _check_match_player(obj)
