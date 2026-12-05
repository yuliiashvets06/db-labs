-- =====================================================================
-- ЛР4. Варіант 12.
-- 2. Тригери цілісності, збережені процедури та функції запитів
-- =====================================================================

\c football

SET ROLE football_app;

-- Назва матчу для повідомлень про помилки: «Шахтар – Ворскла (2026-08-01)»
CREATE FUNCTION match_title(p_match_id INTEGER) RETURNS TEXT AS $$
    SELECT h.name || ' – ' || a.name || ' (' || m.match_date || ')'
    FROM match m
    JOIN team h ON h.team_id = m.home_team_id
    JOIN team a ON a.team_id = m.away_team_id
    WHERE m.match_id = p_match_id;
$$ LANGUAGE sql STABLE;

-- =====================================================================
-- 2.1 ТРИГЕРИ ЦІЛІСНОСТІ (процедурні обмеження предметної області)
-- =====================================================================

-- ---------------------------------------------------------------------
-- Ціна квитка (з ЛР2): розраховується автоматично, якщо не задана явно,
-- і перераховується при зміні стадіону або команд матчу
-- ---------------------------------------------------------------------
CREATE FUNCTION team_price_coef(p_place SMALLINT) RETURNS NUMERIC AS $$
    SELECT CASE WHEN p_place <= 3  THEN 1.5
                WHEN p_place >= 14 THEN 0.6
                ELSE 1.0 END;
$$ LANGUAGE sql IMMUTABLE;

CREATE FUNCTION calc_ticket_price(p_stadium INTEGER, p_home INTEGER, p_away INTEGER)
RETURNS NUMERIC(8, 2) AS $$
    SELECT ROUND(
               (SELECT CASE WHEN capacity <= 10000 THEN 100
                            WHEN capacity <= 40000 THEN 200
                            ELSE 300 END
                FROM stadium WHERE stadium_id = p_stadium)
             * ( team_price_coef((SELECT last_season_place FROM team WHERE team_id = p_home))
               + team_price_coef((SELECT last_season_place FROM team WHERE team_id = p_away)) ) / 2,
           2);
$$ LANGUAGE sql STABLE;

CREATE FUNCTION trg_match_ticket_price() RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'UPDATE' OR NEW.ticket_price IS NULL THEN
        NEW.ticket_price := calc_ticket_price(NEW.stadium_id, NEW.home_team_id, NEW.away_team_id);
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_match_price
BEFORE INSERT OR UPDATE OF stadium_id, home_team_id, away_team_id ON match
FOR EACH ROW EXECUTE FUNCTION trg_match_ticket_price();

-- ---------------------------------------------------------------------
-- Склад на матч (з ЛР2): лише гравці однієї з двох команд матчу
-- ---------------------------------------------------------------------
CREATE FUNCTION trg_check_match_player_team() RETURNS trigger AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM match m
        JOIN player p ON p.player_id = NEW.player_id
        WHERE m.match_id = NEW.match_id
          AND p.team_id IN (m.home_team_id, m.away_team_id)
    ) THEN
        RAISE EXCEPTION 'Гравець % не належить жодній з команд матчу %',
            (SELECT p.last_name || ' ' || p.first_name || ' (' || t.name || ')'
             FROM player p JOIN team t USING (team_id) WHERE p.player_id = NEW.player_id),
            match_title(NEW.match_id);
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_match_player_team
BEFORE INSERT OR UPDATE ON match_player
FOR EACH ROW EXECUTE FUNCTION trg_check_match_player_team();

-- ---------------------------------------------------------------------
-- НОВЕ. Голи узгоджені з рахунком:
--   * гол можна внести лише в зіграний матч (рахунок відомий);
--   * кількість голів команди в матчі не може перевищувати її рахунок
-- ---------------------------------------------------------------------
CREATE FUNCTION trg_check_goal() RETURNS trigger AS $$
DECLARE
    m          match%ROWTYPE;
    v_team     INTEGER;
    v_score    SMALLINT;
    v_recorded INTEGER;
BEGIN
    SELECT * INTO m FROM match WHERE match_id = NEW.match_id;
    IF m.home_score IS NULL THEN
        RAISE EXCEPTION 'Матч % ще не зіграно: гол внести неможливо', match_title(NEW.match_id);
    END IF;

    SELECT team_id INTO v_team FROM player WHERE player_id = NEW.player_id;
    v_score := CASE WHEN v_team = m.home_team_id THEN m.home_score ELSE m.away_score END;

    SELECT count(*) INTO v_recorded
    FROM goal g
    JOIN player p ON p.player_id = g.player_id
    WHERE g.match_id = NEW.match_id
      AND p.team_id = v_team
      AND g.goal_id IS DISTINCT FROM NEW.goal_id;   -- без поточного рядка при UPDATE

    IF v_recorded + 1 > v_score THEN
        RAISE EXCEPTION 'Матч %: команда «%» забила % м''яч(ів), і всі вони вже внесені',
            match_title(NEW.match_id), (SELECT name FROM team WHERE team_id = v_team), v_score;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_goal_check
BEFORE INSERT OR UPDATE ON goal
FOR EACH ROW EXECUTE FUNCTION trg_check_goal();

-- ---------------------------------------------------------------------
-- НОВЕ. Рахунок не може бути меншим за кількість уже внесених голів
-- (і не може бути скасований, якщо голи вже внесено)
-- ---------------------------------------------------------------------
CREATE FUNCTION trg_check_match_score() RETURNS trigger AS $$
DECLARE
    v_home INTEGER;
    v_away INTEGER;
BEGIN
    SELECT count(*) FILTER (WHERE p.team_id = NEW.home_team_id),
           count(*) FILTER (WHERE p.team_id = NEW.away_team_id)
    INTO v_home, v_away
    FROM goal g
    JOIN player p ON p.player_id = g.player_id
    WHERE g.match_id = NEW.match_id;

    IF (v_home + v_away) > 0 AND NEW.home_score IS NULL THEN
        RAISE EXCEPTION 'Матч %: не можна скасувати рахунок, коли внесено голи', match_title(NEW.match_id);
    END IF;
    IF NEW.home_score < v_home OR NEW.away_score < v_away THEN
        RAISE EXCEPTION 'Матч %: рахунок %:% менший за кількість внесених голів %:%',
            match_title(NEW.match_id), NEW.home_score, NEW.away_score, v_home, v_away;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_match_score_check
BEFORE UPDATE OF home_score, away_score ON match
FOR EACH ROW EXECUTE FUNCTION trg_check_match_score();

-- ---------------------------------------------------------------------
-- НОВЕ. Журнал перенесень змагань (історія змін дати / стадіону / ціни)
-- ---------------------------------------------------------------------
CREATE TABLE match_reschedule_log (
    log_id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    match_id        INTEGER       NOT NULL,
    old_date        DATE          NOT NULL,
    new_date        DATE          NOT NULL,
    old_stadium_id  INTEGER       NOT NULL,
    new_stadium_id  INTEGER       NOT NULL,
    old_price       NUMERIC(8, 2) NOT NULL,
    new_price       NUMERIC(8, 2) NOT NULL,
    changed_at      TIMESTAMPTZ   NOT NULL DEFAULT now(),
    changed_by      TEXT          NOT NULL DEFAULT current_user
);

CREATE FUNCTION trg_log_match_reschedule() RETURNS trigger AS $$
BEGIN
    IF (NEW.match_date, NEW.stadium_id) IS DISTINCT FROM (OLD.match_date, OLD.stadium_id) THEN
        INSERT INTO match_reschedule_log (match_id, old_date, new_date, old_stadium_id,
                                          new_stadium_id, old_price, new_price)
        VALUES (NEW.match_id, OLD.match_date, NEW.match_date, OLD.stadium_id,
                NEW.stadium_id, OLD.ticket_price, NEW.ticket_price);
    END IF;
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_match_reschedule_log
AFTER UPDATE OF match_date, stadium_id ON match
FOR EACH ROW EXECUTE FUNCTION trg_log_match_reschedule();

-- =====================================================================
-- 2.2 ЗБЕРЕЖЕНІ ПРОЦЕДУРИ (операції організаторів змагань)
-- =====================================================================

-- Перехід гравця до іншої команди з новим ігровим номером
CREATE PROCEDURE transfer_player(p_player_id INTEGER, p_new_team_id INTEGER,
                                 p_new_number SMALLINT)
LANGUAGE plpgsql AS $$
DECLARE
    v_old_team INTEGER;
BEGIN
    SELECT team_id INTO v_old_team FROM player WHERE player_id = p_player_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Гравця % не знайдено', p_player_id;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM team WHERE team_id = p_new_team_id) THEN
        RAISE EXCEPTION 'Команду % не знайдено', p_new_team_id;
    END IF;
    IF v_old_team = p_new_team_id THEN
        RAISE EXCEPTION 'Гравець уже грає за команду «%»',
            (SELECT name FROM team WHERE team_id = p_new_team_id);
    END IF;
    IF EXISTS (SELECT 1 FROM player WHERE team_id = p_new_team_id AND shirt_number = p_new_number) THEN
        RAISE EXCEPTION 'Номер % у команді «%» уже зайнятий',
            p_new_number, (SELECT name FROM team WHERE team_id = p_new_team_id);
    END IF;

    UPDATE player SET team_id = p_new_team_id, shirt_number = p_new_number
    WHERE player_id = p_player_id;
END;
$$;

-- Перенесення змагання на іншу дату та (за потреби) на інший стадіон.
-- Зіграний матч перенести не можна; правило «один матч на день»
-- перевіряє обмеження EXCLUDE, ціну перераховує тригер, історію пише журнал.
CREATE PROCEDURE reschedule_match(p_match_id INTEGER, p_new_date DATE,
                                  p_new_stadium_id INTEGER DEFAULT NULL)
LANGUAGE plpgsql AS $$
DECLARE
    m match%ROWTYPE;
BEGIN
    SELECT * INTO m FROM match WHERE match_id = p_match_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Матч % не знайдено', p_match_id;
    END IF;
    IF m.home_score IS NOT NULL THEN
        RAISE EXCEPTION 'Матч % уже зіграно — перенесення неможливе', match_title(p_match_id);
    END IF;

    BEGIN
        UPDATE match
        SET match_date = p_new_date,
            stadium_id = COALESCE(p_new_stadium_id, stadium_id)
        WHERE match_id = p_match_id;
    EXCEPTION WHEN exclusion_violation THEN
        RAISE EXCEPTION 'Перенесення матчу % на % неможливе: одна з команд уже має матч цього дня',
            match_title(p_match_id), p_new_date;
    END;
END;
$$;

-- Внесення результату матчу
CREATE PROCEDURE record_match_result(p_match_id INTEGER, p_home_score SMALLINT,
                                     p_away_score SMALLINT)
LANGUAGE plpgsql AS $$
BEGIN
    IF p_home_score IS NULL OR p_away_score IS NULL THEN
        RAISE EXCEPTION 'Рахунок має бути вказаний повністю';
    END IF;
    UPDATE match SET home_score = p_home_score, away_score = p_away_score
    WHERE match_id = p_match_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Матч % не знайдено', p_match_id;
    END IF;
END;
$$;

-- Внесення голу: гравець автоматично додається до складу на матч,
-- якщо його там ще немає (тригери перевіряють команду та рахунок)
CREATE PROCEDURE add_goal(p_match_id INTEGER, p_player_id INTEGER, p_minute SMALLINT)
LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO match_player (match_id, player_id)
    VALUES (p_match_id, p_player_id)
    ON CONFLICT DO NOTHING;

    INSERT INTO goal (match_id, player_id, minute)
    VALUES (p_match_id, p_player_id, p_minute);
END;
$$;

-- =====================================================================
-- 2.3 ФУНКЦІЇ ЗАПИТІВ ВАРІАНТА (логіка вибірки зберігається в БД
--     і повторно використовується REST-кешем)
-- =====================================================================

-- Турнірна таблиця: очки (перемога 3, нічия 1), різниця і забиті м'ячі
CREATE FUNCTION f_standings()
RETURNS TABLE (place BIGINT, team_id INTEGER, team TEXT, played BIGINT, won BIGINT,
               drawn BIGINT, lost BIGINT, goals_for BIGINT, goals_against BIGINT,
               goal_diff BIGINT, points BIGINT)
LANGUAGE sql STABLE AS $$
    WITH results AS (
        SELECT t.team_id, t.name,
               CASE WHEN m.home_team_id = t.team_id THEN m.home_score ELSE m.away_score END AS gf,
               CASE WHEN m.home_team_id = t.team_id THEN m.away_score ELSE m.home_score END AS ga
        FROM team t
        LEFT JOIN match m ON t.team_id IN (m.home_team_id, m.away_team_id)
                         AND m.home_score IS NOT NULL
    ),
    agg AS (
        SELECT team_id, name,
               count(gf)                                    AS played,
               count(*) FILTER (WHERE gf > ga)              AS won,
               count(*) FILTER (WHERE gf = ga)              AS drawn,
               count(*) FILTER (WHERE gf < ga)              AS lost,
               COALESCE(sum(gf), 0)                         AS goals_for,
               COALESCE(sum(ga), 0)                         AS goals_against
        FROM results
        GROUP BY team_id, name
    )
    SELECT RANK() OVER (ORDER BY 3 * won + drawn DESC, goals_for - goals_against DESC, goals_for DESC),
           team_id, name::text, played, won, drawn, lost, goals_for, goals_against,
           goals_for - goals_against, 3 * won + drawn
    FROM agg
    ORDER BY 1, name;
$$;

-- Запит 1. Дати змагань команди, противники та рахунок
CREATE FUNCTION f_team_schedule(p_team TEXT)
RETURNS TABLE (match_id INTEGER, match_date DATE, venue TEXT, opponent TEXT,
               stadium TEXT, score TEXT)
LANGUAGE sql STABLE AS $$
    SELECT m.match_id, m.match_date,
           CASE WHEN m.home_team_id = t.team_id THEN 'вдома' ELSE 'на виїзді' END,
           opp.name::text,
           s.name || ' (' || s.city || ')',
           CASE WHEN m.home_score IS NULL THEN 'не зіграно'
                WHEN m.home_team_id = t.team_id THEN m.home_score || ':' || m.away_score
                ELSE m.away_score || ':' || m.home_score END
    FROM team t
    JOIN match m   ON t.team_id IN (m.home_team_id, m.away_team_id)
    JOIN team opp  ON opp.team_id = CASE WHEN m.home_team_id = t.team_id
                                         THEN m.away_team_id ELSE m.home_team_id END
    JOIN stadium s ON s.stadium_id = m.stadium_id
    WHERE t.name = p_team
    ORDER BY m.match_date;
$$;

-- Запит 2. Гравці матчу, що проходив у вказаний день у вказаному місті
CREATE FUNCTION f_match_players(p_date DATE, p_city TEXT)
RETURNS TABLE (team TEXT, shirt_number SMALLINT, last_name TEXT, first_name TEXT)
LANGUAGE sql STABLE AS $$
    SELECT t.name::text, p.shirt_number, p.last_name::text, p.first_name::text
    FROM match m
    JOIN stadium s       ON s.stadium_id = m.stadium_id
    JOIN match_player mp ON mp.match_id = m.match_id
    JOIN player p        ON p.player_id = mp.player_id
    JOIN team t          ON t.team_id = p.team_id
    WHERE m.match_date = p_date AND s.city = p_city
    ORDER BY t.name, p.shirt_number;
$$;

-- Запит 3. Ціна квитка на матч між вказаними командами
CREATE FUNCTION f_ticket_price(p_team_a TEXT, p_team_b TEXT)
RETURNS TABLE (match_id INTEGER, match_date DATE, home TEXT, away TEXT,
               stadium TEXT, capacity INTEGER, ticket_price NUMERIC)
LANGUAGE sql STABLE AS $$
    SELECT m.match_id, m.match_date, h.name::text, a.name::text, s.name::text,
           s.capacity, m.ticket_price
    FROM match m
    JOIN team h    ON h.team_id = m.home_team_id
    JOIN team a    ON a.team_id = m.away_team_id
    JOIN stadium s ON s.stadium_id = m.stadium_id
    WHERE (h.name, a.name) IN ((p_team_a, p_team_b), (p_team_b, p_team_a))
    ORDER BY m.match_date;
$$;

-- Запит 4. Бомбардири турніру (усі гравці з голами; лідер — перший рядок)
CREATE FUNCTION f_top_scorers()
RETURNS TABLE (player_id INTEGER, player TEXT, team TEXT, goals BIGINT, place BIGINT)
LANGUAGE sql STABLE AS $$
    SELECT p.player_id, p.last_name || ' ' || p.first_name, t.name::text, count(*),
           RANK() OVER (ORDER BY count(*) DESC)
    FROM goal g
    JOIN player p ON p.player_id = g.player_id
    JOIN team t   ON t.team_id = p.team_id
    GROUP BY p.player_id, p.last_name, p.first_name, t.name
    ORDER BY count(*) DESC, p.last_name;
$$;

-- Запит 5. Команди з найкращою та найгіршою різницею м'ячів
CREATE FUNCTION f_goal_diff_extremes()
RETURNS TABLE (kind TEXT, team TEXT, goals_for BIGINT, goals_against BIGINT, goal_diff BIGINT)
LANGUAGE sql STABLE AS $$
    WITH s AS (SELECT * FROM f_standings())
    SELECT CASE WHEN s.goal_diff = (SELECT max(goal_diff) FROM s) THEN 'найкраща' ELSE 'найгірша' END,
           s.team, s.goals_for, s.goals_against, s.goal_diff
    FROM s
    WHERE s.goal_diff IN ((SELECT max(goal_diff) FROM s), (SELECT min(goal_diff) FROM s))
    ORDER BY s.goal_diff DESC, s.team;
$$;

-- Запит 6. Наймолодший учасник турніру (зіграв хоча б один матч)
CREATE FUNCTION f_youngest_participants()
RETURNS TABLE (player TEXT, team TEXT, birth_date DATE, age INTEGER)
LANGUAGE sql STABLE AS $$
    SELECT p.last_name || ' ' || p.first_name, t.name::text, p.birth_date,
           EXTRACT(YEAR FROM age(CURRENT_DATE, p.birth_date))::int
    FROM player p
    JOIN team t ON t.team_id = p.team_id
    WHERE EXISTS (SELECT 1 FROM match_player mp WHERE mp.player_id = p.player_id)
    ORDER BY p.birth_date DESC
    FETCH FIRST 1 ROWS WITH TIES;
$$;

-- Запит 7. Команди, що зайняли призові місця
CREATE FUNCTION f_prize_winners()
RETURNS TABLE (place BIGINT, team TEXT, played BIGINT, points BIGINT, goal_diff BIGINT)
LANGUAGE sql STABLE AS $$
    SELECT place, team, played, points, goal_diff
    FROM f_standings()
    WHERE place <= 3
    ORDER BY place, team;
$$;
