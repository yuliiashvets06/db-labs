"""Запити з варіанта 12, виконані засобами ORM (без «чистого» SQL)."""
from dataclasses import dataclass
from datetime import date
from typing import List

from sqlalchemy import and_, desc, func, or_, select
from sqlalchemy.orm import Session, aliased

from models import Goal, Match, MatchPlayer, Player, Stadium, Team


# 1. Дати змагань зазначеної команди, її противники та рахунок
def team_schedule(session: Session, team_name: str) -> List[tuple]:
    team = session.scalars(select(Team).where(Team.name == team_name)).one()
    matches = session.scalars(
        select(Match)
        .where(or_(Match.home_team_id == team.team_id, Match.away_team_id == team.team_id))
        .order_by(Match.match_date)
    ).all()
    return [(m.match_date,
             "вдома" if m.home_team is team else "на виїзді",
             m.opponent_of(team).name,
             f"{m.stadium.name} ({m.stadium.city})",
             m.score_for(team))
            for m in matches]


# 2. Номери та прізвища гравців команд, які брали участь у змаганні,
#    що проходило у вказаний день у вказаному місті
def match_participants(session: Session, day: date, city: str) -> List[tuple]:
    rows = session.execute(
        select(Team.name, Player.shirt_number, Player.last_name, Player.first_name)
        .select_from(Player)
        .join(Player.team)
        .join(Player.match_entries)
        .join(MatchPlayer.match)
        .join(Match.stadium)
        .where(Match.match_date == day, Stadium.city == city)
        .order_by(Team.name, Player.shirt_number)
    ).all()
    return [tuple(r) for r in rows]


# 3. Ціна квитка на матч між вказаними командами
def ticket_price(session: Session, team_a: str, team_b: str) -> List[tuple]:
    home, away = aliased(Team), aliased(Team)
    rows = session.execute(
        select(Match.match_date, home.name, away.name, Stadium.name,
               Stadium.capacity, Match.ticket_price)
        .select_from(Match)
        .join(home, Match.home_team)
        .join(away, Match.away_team)
        .join(Match.stadium)
        .where(or_(and_(home.name == team_a, away.name == team_b),
                   and_(home.name == team_b, away.name == team_a)))
        .order_by(Match.match_date)
    ).all()
    return [tuple(r) for r in rows]


# 4. Гравець, який забив у турнірі найбільшу кількість м'ячів
def top_scorers(session: Session) -> List[tuple]:
    goals = func.count(Goal.goal_id).label("goals")
    rows = session.execute(
        select(Player, goals)
        .join(Goal, Goal.player_id == Player.player_id)
        .group_by(Player.player_id)
        .order_by(desc(goals))
    ).all()
    if not rows:
        return []
    best = rows[0].goals
    # якщо кілька гравців мають однаковий максимум, виводимо всіх
    return [(p.full_name, p.team.name, n) for p, n in rows if n == best]


@dataclass
class TeamStats:
    name: str
    played: int = 0
    won: int = 0
    drawn: int = 0
    lost: int = 0
    goals_for: int = 0
    goals_against: int = 0

    @property
    def goal_diff(self) -> int:
        return self.goals_for - self.goals_against

    @property
    def points(self) -> int:
        return 3 * self.won + self.drawn


def standings(session: Session) -> List[TeamStats]:
    """Турнірна таблиця за зіграними матчами."""
    stats = {t.team_id: TeamStats(t.name)
             for t in session.scalars(select(Team).order_by(Team.name))}
    played = session.scalars(select(Match).where(Match.home_score.is_not(None))).all()
    for m in played:
        for team_id, gf, ga in ((m.home_team_id, m.home_score, m.away_score),
                                (m.away_team_id, m.away_score, m.home_score)):
            s = stats[team_id]
            s.played += 1
            s.goals_for += gf
            s.goals_against += ga
            if gf > ga:
                s.won += 1
            elif gf == ga:
                s.drawn += 1
            else:
                s.lost += 1
    return sorted(stats.values(), key=lambda s: (-s.points, -s.goal_diff, -s.goals_for, s.name))


# 5. Команди, які мають найкращу та найгіршу різницю забитих та пропущених м'ячів
def best_and_worst_goal_diff(session: Session) -> List[tuple]:
    table = standings(session)
    best = max(s.goal_diff for s in table)
    worst = min(s.goal_diff for s in table)
    rows = [("найкраща", s) for s in table if s.goal_diff == best]
    rows += [("найгірша", s) for s in table if s.goal_diff == worst]
    return [(label, s.name, s.goals_for, s.goals_against, s.goal_diff) for label, s in rows]


# 6. Наймолодший учасник турніру (гравець, який зіграв хоча б один матч)
def youngest_participants(session: Session) -> List[tuple]:
    participants = session.scalars(
        select(Player)
        .where(Player.match_entries.any())
        .order_by(Player.birth_date.desc())
    ).all()
    if not participants:
        return []
    youngest = participants[0].birth_date
    return [(p.full_name, p.team.name, p.birth_date, p.age())
            for p in participants if p.birth_date == youngest]


# 7. Команди, які зайняли призові місця
def prize_winners(session: Session) -> List[tuple]:
    table = standings(session)
    result, place = [], 0
    for i, s in enumerate(table):
        prev = table[i - 1] if i else None
        # однакові показники — однакове місце (як RANK() у SQL)
        if not prev or (s.points, s.goal_diff, s.goals_for) != (prev.points, prev.goal_diff, prev.goals_for):
            place = i + 1
        if place > 3:
            break
        result.append((place, s.name, s.played, s.points, s.goal_diff))
    return result
