"""SQL-запити застосунку. Кожна функція приймає відкриту транзакцію tx (db.Tx).

Параметри передаються через зв'язані змінні (:name), а не конкатенацією
рядків, що виключає SQL-ін'єкції. Для приведення типів використовується
CAST(:x AS ...), бо запис :x::type SQLAlchemy не розпізнає як параметр.
"""

# ----------------------------------------------------------------- команди
def teams(tx):
    return tx.all("""
        SELECT t.team_id, t.name, t.city, t.coach_name, t.last_season_place,
               (SELECT count(*) FROM player p WHERE p.team_id = t.team_id) AS players,
               (SELECT count(*) FROM match m
                 WHERE t.team_id IN (m.home_team_id, m.away_team_id)) AS matches
        FROM team t ORDER BY t.name""")


def team(tx, team_id):
    return tx.one("SELECT * FROM team WHERE team_id = :id", id=team_id)


def team_options(tx):
    return [(r["team_id"], r["name"]) for r in tx.all("SELECT team_id, name FROM team ORDER BY name")]


def insert_team(tx, v):
    return tx.scalar("""
        INSERT INTO team (name, city, coach_name, last_season_place)
        VALUES (:name, :city, :coach_name, :last_season_place) RETURNING team_id""", **v)


def update_team(tx, team_id, v):
    tx.run("""
        UPDATE team SET name = :name, city = :city, coach_name = :coach_name,
                        last_season_place = :last_season_place
        WHERE team_id = :id""", id=team_id, **v)


def delete_team(tx, team_id):
    tx.run("DELETE FROM team WHERE team_id = :id", id=team_id)


def team_schedule(tx, team_name):
    return tx.all("SELECT * FROM f_team_schedule(:name)", name=team_name)


# ----------------------------------------------------------------- гравці
PLAYER_COLUMNS = """
    p.player_id, p.team_id, t.name AS team, p.last_name, p.first_name, p.birth_date,
    EXTRACT(YEAR FROM age(CURRENT_DATE, p.birth_date))::int AS age,
    p.shirt_number, p.position,
    (SELECT count(*) FROM match_player mp WHERE mp.player_id = p.player_id) AS matches,
    (SELECT count(*) FROM goal g WHERE g.player_id = p.player_id) AS goals"""


def players(tx, team_id=None):
    return tx.all(f"""
        SELECT {PLAYER_COLUMNS}
        FROM player p JOIN team t ON t.team_id = p.team_id
        WHERE CAST(:team AS integer) IS NULL OR p.team_id = :team
        ORDER BY t.name, p.shirt_number""", team=team_id)


def player(tx, player_id):
    return tx.one(f"""
        SELECT {PLAYER_COLUMNS}
        FROM player p JOIN team t ON t.team_id = p.team_id
        WHERE p.player_id = :id""", id=player_id)


def insert_player(tx, v):
    return tx.scalar("""
        INSERT INTO player (team_id, last_name, first_name, birth_date, shirt_number, position)
        VALUES (:team_id, :last_name, :first_name, :birth_date, :shirt_number, :position)
        RETURNING player_id""", **v)


def update_player(tx, player_id, v):
    tx.run("""
        UPDATE player SET last_name = :last_name, first_name = :first_name,
               birth_date = :birth_date, shirt_number = :shirt_number, position = :position
        WHERE player_id = :id""", id=player_id, **v)


def transfer_player(tx, player_id, team_id, number):
    # збережена процедура з ЛР4: перевірки + оновлення в одній транзакції
    tx.run("CALL transfer_player(:p, :t, CAST(:n AS smallint))", p=player_id, t=team_id, n=number)


def delete_player(tx, player_id):
    tx.run("DELETE FROM player WHERE player_id = :id", id=player_id)


def player_matches(tx, player_id):
    return tx.all("""
        SELECT m.match_id, m.match_date, h.name AS home, a.name AS away,
               m.home_score, m.away_score,
               (SELECT count(*) FROM goal g
                 WHERE g.match_id = m.match_id AND g.player_id = :id) AS goals
        FROM match_player mp
        JOIN match m ON m.match_id = mp.match_id
        JOIN team h ON h.team_id = m.home_team_id
        JOIN team a ON a.team_id = m.away_team_id
        WHERE mp.player_id = :id
        ORDER BY m.match_date""", id=player_id)


# ----------------------------------------------------------------- стадіони
def stadiums(tx):
    return tx.all("""
        SELECT s.*, (SELECT count(*) FROM match m WHERE m.stadium_id = s.stadium_id) AS matches
        FROM stadium s ORDER BY s.city, s.name""")


def stadium(tx, stadium_id):
    return tx.one("SELECT * FROM stadium WHERE stadium_id = :id", id=stadium_id)


def stadium_options(tx):
    return [(r["stadium_id"], f'{r["name"]} ({r["city"]}, {r["capacity"]} місць)')
            for r in tx.all("SELECT * FROM stadium ORDER BY city, name")]


def insert_stadium(tx, v):
    return tx.scalar("""
        INSERT INTO stadium (name, city, capacity) VALUES (:name, :city, :capacity)
        RETURNING stadium_id""", **v)


def update_stadium(tx, stadium_id, v):
    tx.run("UPDATE stadium SET name = :name, city = :city, capacity = :capacity "
           "WHERE stadium_id = :id", id=stadium_id, **v)


def delete_stadium(tx, stadium_id):
    tx.run("DELETE FROM stadium WHERE stadium_id = :id", id=stadium_id)


# ----------------------------------------------------------------- матчі
MATCH_COLUMNS = """
    m.match_id, m.match_date, m.home_team_id, m.away_team_id, m.stadium_id,
    h.name AS home, a.name AS away, s.name AS stadium, s.city, s.capacity,
    m.home_score, m.away_score, m.ticket_price"""

MATCH_JOINS = """
    FROM match m
    JOIN team h ON h.team_id = m.home_team_id
    JOIN team a ON a.team_id = m.away_team_id
    JOIN stadium s ON s.stadium_id = m.stadium_id"""


def matches(tx, played=None):
    return tx.all(f"""
        SELECT {MATCH_COLUMNS} {MATCH_JOINS}
        WHERE CAST(:played AS boolean) IS NULL
           OR (m.home_score IS NOT NULL) = CAST(:played AS boolean)
        ORDER BY m.match_date, m.match_id""", played=played)


def match(tx, match_id):
    return tx.one(f"SELECT {MATCH_COLUMNS} {MATCH_JOINS} WHERE m.match_id = :id", id=match_id)


def insert_match(tx, v):
    # ціну квитка розраховує тригер trg_match_price (ЛР2/ЛР4)
    return tx.scalar("""
        INSERT INTO match (match_date, home_team_id, away_team_id, stadium_id)
        VALUES (:match_date, :home_team_id, :away_team_id, :stadium_id)
        RETURNING match_id""", **v)


def reschedule_match(tx, match_id, new_date, stadium_id):
    tx.run("CALL reschedule_match(:m, CAST(:d AS date), :s)", m=match_id, d=new_date, s=stadium_id)


def record_result(tx, match_id, home, away):
    tx.run("CALL record_match_result(:m, CAST(:h AS smallint), CAST(:a AS smallint))",
           m=match_id, h=home, a=away)


def delete_match(tx, match_id):
    tx.run("DELETE FROM match WHERE match_id = :id", id=match_id)


def lineup(tx, match_id):
    return tx.all("""
        SELECT p.player_id, p.team_id, t.name AS team, p.shirt_number, p.last_name, p.first_name,
               p.position,
               EXISTS (SELECT 1 FROM match_player mp
                        WHERE mp.match_id = :m AND mp.player_id = p.player_id) AS in_lineup,
               (SELECT count(*) FROM goal g
                 WHERE g.match_id = :m AND g.player_id = p.player_id) AS goals
        FROM player p JOIN team t ON t.team_id = p.team_id
        WHERE p.team_id IN (SELECT home_team_id FROM match WHERE match_id = :m
                            UNION SELECT away_team_id FROM match WHERE match_id = :m)
           OR EXISTS (SELECT 1 FROM match_player mp
                       WHERE mp.match_id = :m AND mp.player_id = p.player_id)
        ORDER BY t.name, p.shirt_number""", m=match_id)


def add_to_lineup(tx, match_id, player_id):
    tx.run("INSERT INTO match_player (match_id, player_id) VALUES (:m, :p)", m=match_id, p=player_id)


def remove_from_lineup(tx, match_id, player_id):
    tx.run("DELETE FROM match_player WHERE match_id = :m AND player_id = :p", m=match_id, p=player_id)


def goals(tx, match_id):
    return tx.all("""
        SELECT g.goal_id, g.minute, p.player_id, p.last_name || ' ' || p.first_name AS player,
               t.name AS team
        FROM goal g JOIN player p ON p.player_id = g.player_id JOIN team t ON t.team_id = p.team_id
        WHERE g.match_id = :m ORDER BY g.minute""", m=match_id)


def add_goal(tx, match_id, player_id, minute):
    # процедура додає гравця до складу (якщо треба), тригер звіряє з рахунком
    tx.run("CALL add_goal(:m, :p, CAST(:min AS smallint))", m=match_id, p=player_id, min=minute)


def delete_goal(tx, match_id, goal_id):
    tx.run("DELETE FROM goal WHERE goal_id = :g AND match_id = :m", g=goal_id, m=match_id)


# ----------------------------------------------------------------- аналітика
def standings(tx):
    return tx.all("SELECT * FROM f_standings()")


def top_scorers(tx, limit=5):
    return tx.all("SELECT * FROM f_top_scorers() LIMIT :n", n=limit)


def q_team_schedule(tx, team_name):
    return tx.all("SELECT * FROM f_team_schedule(:t)", t=team_name)


def q_match_players(tx, day, city):
    return tx.all("SELECT * FROM f_match_players(CAST(:d AS date), :c)", d=day, c=city)


def q_ticket_price(tx, a, b):
    return tx.all("SELECT * FROM f_ticket_price(:a, :b)", a=a, b=b)


def q_top_scorer(tx):
    return tx.all("SELECT * FROM f_top_scorers() WHERE place = 1")


def q_goal_diff(tx):
    return tx.all("SELECT * FROM f_goal_diff_extremes()")


def q_youngest(tx):
    return tx.all("SELECT * FROM f_youngest_participants()")


def q_prize_winners(tx):
    return tx.all("SELECT * FROM f_prize_winners()")


def match_dates_cities(tx):
    return tx.all("""
        SELECT DISTINCT m.match_date, s.city FROM match m JOIN stadium s USING (stadium_id)
        WHERE m.home_score IS NOT NULL ORDER BY 1, 2""")


def cities(tx):
    return [r["city"] for r in tx.all("SELECT DISTINCT city FROM stadium ORDER BY city")]


def reschedule_log(tx):
    return tx.all("""
        SELECT l.*, h.name AS home, a.name AS away, so.name AS old_stadium, sn.name AS new_stadium
        FROM match_reschedule_log l
        JOIN match m ON m.match_id = l.match_id
        JOIN team h ON h.team_id = m.home_team_id
        JOIN team a ON a.team_id = m.away_team_id
        JOIN stadium so ON so.stadium_id = l.old_stadium_id
        JOIN stadium sn ON sn.stadium_id = l.new_stadium_id
        ORDER BY l.log_id DESC""")


def cache_log(tx, limit=20):
    return tx.all("SELECT * FROM cache_log ORDER BY log_id DESC LIMIT :n", n=limit)


def counts(tx):
    return tx.one("""
        SELECT (SELECT count(*) FROM team) AS teams, (SELECT count(*) FROM player) AS players,
               (SELECT count(*) FROM stadium) AS stadiums, (SELECT count(*) FROM match) AS matches,
               (SELECT count(*) FROM match WHERE home_score IS NOT NULL) AS played,
               (SELECT count(*) FROM goal) AS goals""")
