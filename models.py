"""ORM-моделі БД «Першість країни з футболу» (варіант 12).

Відповідають реляційній схемі з ЛР2: team, stadium, player, match,
match_player, goal. Обмеження цілісності задано декларативно
(ключі, UNIQUE, CHECK), а правила предметної області, які в ЛР2
виконували EXCLUDE та тригери, реалізовано подіями ORM (див. rules.py).
"""
from __future__ import annotations

import datetime
from decimal import Decimal
from typing import List, Optional

from sqlalchemy import (CheckConstraint, Date, ForeignKey, ForeignKeyConstraint,
                        Numeric, SmallInteger, String, UniqueConstraint)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

POSITIONS = ("воротар", "захисник", "півзахисник", "нападник")


class Base(DeclarativeBase):
    pass


class Team(Base):
    """Команда — стрижнева сутність."""
    __tablename__ = "team"
    __table_args__ = (
        CheckConstraint("last_season_place BETWEEN 1 AND 16", name="team_last_place_ck"),
    )

    team_id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    city: Mapped[str] = mapped_column(String(100))
    coach_name: Mapped[str] = mapped_column(String(150))
    # NULL — команда не грала в першості минулого сезону
    last_season_place: Mapped[Optional[int]] = mapped_column(SmallInteger, unique=True)

    players: Mapped[List["Player"]] = relationship(back_populates="team")
    home_matches: Mapped[List["Match"]] = relationship(
        back_populates="home_team", foreign_keys="Match.home_team_id")
    away_matches: Mapped[List["Match"]] = relationship(
        back_populates="away_team", foreign_keys="Match.away_team_id")

    @property
    def matches(self) -> List["Match"]:
        """Розклад змагань команди (вдома й на виїзді), упорядкований за датою."""
        return sorted(self.home_matches + self.away_matches, key=lambda m: m.match_date)

    def __repr__(self) -> str:
        return f"Team({self.name!r})"


class Stadium(Base):
    """Стадіон — стрижнева сутність."""
    __tablename__ = "stadium"
    __table_args__ = (
        UniqueConstraint("name", "city", name="stadium_name_city_uq"),
        CheckConstraint("capacity > 0", name="stadium_capacity_ck"),
    )

    stadium_id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    city: Mapped[str] = mapped_column(String(100))
    capacity: Mapped[int]

    matches: Mapped[List["Match"]] = relationship(back_populates="stadium")

    def __repr__(self) -> str:
        return f"Stadium({self.name!r}, {self.city!r})"


class Player(Base):
    """Гравець — сутність, що позначає команду."""
    __tablename__ = "player"
    __table_args__ = (
        UniqueConstraint("team_id", "shirt_number", name="player_team_number_uq"),
        CheckConstraint("shirt_number BETWEEN 1 AND 99", name="player_number_ck"),
        CheckConstraint("position IN ('воротар', 'захисник', 'півзахисник', 'нападник')",
                        name="player_position_ck"),
    )

    player_id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("team.team_id", ondelete="RESTRICT"))
    last_name: Mapped[str] = mapped_column(String(100))
    first_name: Mapped[str] = mapped_column(String(100))
    birth_date: Mapped[datetime.date] = mapped_column(Date)
    shirt_number: Mapped[int] = mapped_column(SmallInteger)
    position: Mapped[str] = mapped_column(String(20))

    team: Mapped[Team] = relationship(back_populates="players")
    match_entries: Mapped[List["MatchPlayer"]] = relationship(back_populates="player")

    @property
    def full_name(self) -> str:
        return f"{self.last_name} {self.first_name}"

    def age(self, on: Optional[datetime.date] = None) -> int:
        """Вік не зберігається в БД, а обчислюється з дати народження."""
        on = on or datetime.date.today()
        b = self.birth_date
        return on.year - b.year - ((on.month, on.day) < (b.month, b.day))

    def __repr__(self) -> str:
        return f"Player({self.full_name!r}, №{self.shirt_number})"


class Match(Base):
    """Матч — асоціативна сутність: господар + гість + стадіон + дата."""
    __tablename__ = "match"
    __table_args__ = (
        CheckConstraint("home_team_id <> away_team_id", name="match_teams_differ_ck"),
        CheckConstraint("home_score >= 0 AND away_score >= 0", name="match_score_ck"),
        CheckConstraint("(home_score IS NULL) = (away_score IS NULL)", name="match_score_both_ck"),
        CheckConstraint("ticket_price > 0", name="match_price_ck"),
    )

    match_id: Mapped[int] = mapped_column(primary_key=True)
    match_date: Mapped[datetime.date] = mapped_column(Date, index=True)
    home_team_id: Mapped[int] = mapped_column(ForeignKey("team.team_id", ondelete="RESTRICT"))
    away_team_id: Mapped[int] = mapped_column(ForeignKey("team.team_id", ondelete="RESTRICT"))
    stadium_id: Mapped[int] = mapped_column(ForeignKey("stadium.stadium_id", ondelete="RESTRICT"))
    # рахунок невизначений (NULL), доки матч не зіграно
    home_score: Mapped[Optional[int]] = mapped_column(SmallInteger)
    away_score: Mapped[Optional[int]] = mapped_column(SmallInteger)
    # розраховується автоматично (rules.py), якщо не задано явно
    ticket_price: Mapped[Decimal] = mapped_column(Numeric(8, 2))

    home_team: Mapped[Team] = relationship(back_populates="home_matches", foreign_keys=[home_team_id])
    away_team: Mapped[Team] = relationship(back_populates="away_matches", foreign_keys=[away_team_id])
    stadium: Mapped[Stadium] = relationship(back_populates="matches")
    lineup: Mapped[List["MatchPlayer"]] = relationship(
        back_populates="match", cascade="all, delete-orphan", passive_deletes=True)

    @property
    def is_played(self) -> bool:
        return self.home_score is not None

    def opponent_of(self, team: Team) -> Team:
        return self.away_team if self.home_team is team else self.home_team

    def score_for(self, team: Team) -> str:
        """Рахунок з погляду заданої команди: «забито : пропущено»."""
        if not self.is_played:
            return "не зіграно"
        if self.home_team is team:
            return f"{self.home_score}:{self.away_score}"
        return f"{self.away_score}:{self.home_score}"

    def __repr__(self) -> str:
        return f"Match({self.match_date}, {self.home_team.name} – {self.away_team.name})"


class MatchPlayer(Base):
    """Склад на матч — асоціативна сутність (M:N «матч — гравець»)."""
    __tablename__ = "match_player"

    match_id: Mapped[int] = mapped_column(
        ForeignKey("match.match_id", ondelete="CASCADE"), primary_key=True)
    player_id: Mapped[int] = mapped_column(
        ForeignKey("player.player_id", ondelete="RESTRICT"), primary_key=True)

    match: Mapped[Match] = relationship(back_populates="lineup")
    player: Mapped[Player] = relationship(back_populates="match_entries")
    goals: Mapped[List["Goal"]] = relationship(
        back_populates="match_player", cascade="all, delete-orphan", passive_deletes=True)


class Goal(Base):
    """Гол — характеристична сутність складу на матч."""
    __tablename__ = "goal"
    __table_args__ = (
        # гол може забити лише гравець, який брав участь у цьому матчі
        ForeignKeyConstraint(["match_id", "player_id"],
                             ["match_player.match_id", "match_player.player_id"],
                             ondelete="CASCADE", name="goal_match_player_fk"),
        CheckConstraint("minute BETWEEN 1 AND 130", name="goal_minute_ck"),
    )

    goal_id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int]
    player_id: Mapped[int]
    minute: Mapped[int] = mapped_column(SmallInteger)

    match_player: Mapped[MatchPlayer] = relationship(back_populates="goals")
