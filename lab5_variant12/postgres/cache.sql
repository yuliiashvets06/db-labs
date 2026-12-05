-- =====================================================================
-- ЛР4. Варіант 12.
-- 3. Кешування даних у memcached (pgmemcache) і синхронізація тригерами
--
-- Ключ memcached = URI ресурсу REST API, значення = JSON-документ.
-- nginx читає значення за ключем "$uri" і повертає його клієнту.
--
--   /api/teams              список команд
--   /api/teams/{id}         команда: склад і розклад змагань
--   /api/matches            розклад і результати всіх матчів
--   /api/matches/{id}       матч: склад на матч, голи, ціна квитка
--   /api/standings          турнірна таблиця
--   /api/top-scorers        бомбардири
-- =====================================================================

\c football

SET ROLE football_app;

-- ---------------------------------------------------------------------
-- 3.1 Журнал операцій з кешем (для перевірки та налагодження)
-- ---------------------------------------------------------------------
CREATE TABLE cache_log (
    log_id     BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    logged_at  TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    txid       BIGINT      NOT NULL DEFAULT txid_current(),
    operation  TEXT        NOT NULL CHECK (operation IN ('set', 'delete', 'flush')),
    cache_key  TEXT,
    ok         BOOLEAN     NOT NULL,
    note       TEXT
);

-- ---------------------------------------------------------------------
-- 3.2 Базові операції з кешем.
-- Помилка memcached (сервер недоступний тощо) не повинна скасовувати
-- зміну даних у БД: вона перехоплюється й фіксується в журналі.
-- ---------------------------------------------------------------------
CREATE FUNCTION cache_set(p_key TEXT, p_value JSONB) RETURNS BOOLEAN AS $$
DECLARE
    v_ok   BOOLEAN;
    v_note TEXT;
BEGIN
    BEGIN
        v_ok := memcache_set(p_key, p_value::text);
    EXCEPTION WHEN OTHERS THEN
        v_ok := false;
        v_note := SQLERRM;
    END;
    INSERT INTO cache_log (operation, cache_key, ok, note)
    VALUES ('set', p_key, COALESCE(v_ok, false), v_note);
    RETURN COALESCE(v_ok, false);
END;
$$ LANGUAGE plpgsql;

CREATE FUNCTION cache_delete(p_key TEXT) RETURNS BOOLEAN AS $$
DECLARE
    v_ok   BOOLEAN;
    v_note TEXT;
BEGIN
    BEGIN
        v_ok := memcache_delete(p_key);   -- false, якщо ключа вже немає
    EXCEPTION WHEN OTHERS THEN
        v_ok := false;
        v_note := SQLERRM;
    END;
    INSERT INTO cache_log (operation, cache_key, ok, note)
    VALUES ('delete', p_key, COALESCE(v_ok, false), v_note);
    RETURN COALESCE(v_ok, false);
END;
$$ LANGUAGE plpgsql;

-- Перевірка: ключ ще не оброблявся в поточній транзакції.
-- Відкладені тригери спрацьовують при COMMIT, коли всі зміни вже внесено,
-- тому кожен ресурс достатньо перебудувати один раз за транзакцію.
-- Оброблені ключі зберігаються в параметрі сеансу cache.tx_keys, заданому
-- з is_local = true: PostgreSQL сам скидає його в кінці транзакції.
CREATE FUNCTION cache_first_in_tx(p_key TEXT) RETURNS BOOLEAN AS $$
DECLARE
    v_keys TEXT := COALESCE(current_setting('cache.tx_keys', true), '');
    v_item TEXT := '|' || p_key || '|';
BEGIN
    IF position(v_item IN v_keys) > 0 THEN
        RETURN false;
    END IF;
    PERFORM set_config('cache.tx_keys', v_keys || v_item, true);
    RETURN true;
END;
$$ LANGUAGE plpgsql;

-- ---------------------------------------------------------------------
-- 3.3 Формування JSON-документів ресурсів
-- (PL/pgSQL: план запиту кешується в сеансі, на відміну від SQL-функцій)
-- ---------------------------------------------------------------------
CREATE FUNCTION json_team(p_team_id INTEGER) RETURNS JSONB
LANGUAGE plpgsql STABLE AS $$
BEGIN
    RETURN (
        SELECT jsonb_build_object(
            'team_id', t.team_id,
            'name', t.name,
            'city', t.city,
            'coach', t.coach_name,
            'last_season_place', t.last_season_place,
            'players', COALESCE((
                SELECT jsonb_agg(jsonb_build_object(
                           'player_id', p.player_id,
                           'number', p.shirt_number,
                           'last_name', p.last_name,
                           'first_name', p.first_name,
                           'position', p.position,
                           'birth_date', p.birth_date,
                           'age', EXTRACT(YEAR FROM age(CURRENT_DATE, p.birth_date))::int)
                       ORDER BY p.shirt_number)
                FROM player p WHERE p.team_id = t.team_id), '[]'::jsonb),
            'matches', COALESCE((
                SELECT jsonb_agg(jsonb_build_object(
                           'match_id', s.match_id,
                           'date', s.match_date,
                           'venue', s.venue,
                           'opponent', s.opponent,
                           'stadium', s.stadium,
                           'score', s.score)
                       ORDER BY s.match_date)
                FROM f_team_schedule(t.name) s), '[]'::jsonb))
        FROM team t
        WHERE t.team_id = p_team_id
    );
END;
$$;

CREATE FUNCTION json_teams() RETURNS JSONB
LANGUAGE plpgsql STABLE AS $$
BEGIN
    RETURN (
        SELECT COALESCE(jsonb_agg(jsonb_build_object(
                   'team_id', t.team_id,
                   'name', t.name,
                   'city', t.city,
                   'coach', t.coach_name,
                   'last_season_place', t.last_season_place,
                   'players_count', (SELECT count(*) FROM player p WHERE p.team_id = t.team_id),
                   'href', '/api/teams/' || t.team_id)
               ORDER BY t.name), '[]'::jsonb)
        FROM team t
    );
END;
$$;

CREATE FUNCTION json_match(p_match_id INTEGER) RETURNS JSONB
LANGUAGE plpgsql STABLE AS $$
BEGIN
    RETURN (
        SELECT jsonb_build_object(
            'match_id', m.match_id,
            'date', m.match_date,
            'home_team', jsonb_build_object('team_id', h.team_id, 'name', h.name),
            'away_team', jsonb_build_object('team_id', a.team_id, 'name', a.name),
            'stadium', jsonb_build_object('stadium_id', s.stadium_id, 'name', s.name,
                                          'city', s.city, 'capacity', s.capacity),
            'played', m.home_score IS NOT NULL,
            'score', CASE WHEN m.home_score IS NULL THEN NULL
                          ELSE jsonb_build_object('home', m.home_score, 'away', m.away_score) END,
            'ticket_price', m.ticket_price::text,
            'lineup', COALESCE((
                SELECT jsonb_agg(jsonb_build_object(
                           'player_id', p.player_id,
                           'team', t.name,
                           'number', p.shirt_number,
                           'name', p.last_name || ' ' || p.first_name)
                       ORDER BY t.name, p.shirt_number)
                FROM match_player mp
                JOIN player p ON p.player_id = mp.player_id
                JOIN team t   ON t.team_id = p.team_id
                WHERE mp.match_id = m.match_id), '[]'::jsonb),
            'goals', COALESCE((
                SELECT jsonb_agg(jsonb_build_object(
                           'minute', g.minute,
                           'player', p.last_name || ' ' || p.first_name,
                           'team', t.name)
                       ORDER BY g.minute)
                FROM goal g
                JOIN player p ON p.player_id = g.player_id
                JOIN team t   ON t.team_id = p.team_id
                WHERE g.match_id = m.match_id), '[]'::jsonb))
        FROM match m
        JOIN team h    ON h.team_id = m.home_team_id
        JOIN team a    ON a.team_id = m.away_team_id
        JOIN stadium s ON s.stadium_id = m.stadium_id
        WHERE m.match_id = p_match_id
    );
END;
$$;

CREATE FUNCTION json_matches() RETURNS JSONB
LANGUAGE plpgsql STABLE AS $$
BEGIN
    RETURN (
        SELECT COALESCE(jsonb_agg(jsonb_build_object(
                   'match_id', m.match_id,
                   'date', m.match_date,
                   'home_team', h.name,
                   'away_team', a.name,
                   'stadium', s.name || ' (' || s.city || ')',
                   'score', CASE WHEN m.home_score IS NULL THEN NULL
                                 ELSE m.home_score || ':' || m.away_score END,
                   'ticket_price', m.ticket_price::text,
                   'href', '/api/matches/' || m.match_id)
               ORDER BY m.match_date, m.match_id), '[]'::jsonb)
        FROM match m
        JOIN team h    ON h.team_id = m.home_team_id
        JOIN team a    ON a.team_id = m.away_team_id
        JOIN stadium s ON s.stadium_id = m.stadium_id
    );
END;
$$;

CREATE FUNCTION json_standings() RETURNS JSONB
LANGUAGE plpgsql STABLE AS $$
BEGIN
    RETURN (
        SELECT COALESCE(jsonb_agg(to_jsonb(s) ORDER BY s.place, s.team), '[]'::jsonb)
        FROM f_standings() s
    );
END;
$$;

CREATE FUNCTION json_top_scorers() RETURNS JSONB
LANGUAGE plpgsql STABLE AS $$
BEGIN
    RETURN (
        SELECT COALESCE(jsonb_agg(to_jsonb(s) ORDER BY s.goals DESC, s.player), '[]'::jsonb)
        FROM f_top_scorers() s
    );
END;
$$;

-- ---------------------------------------------------------------------
-- 3.4 Оновлення окремих ресурсів у кеші (з дедуплікацією в межах транзакції)
-- ---------------------------------------------------------------------
CREATE FUNCTION cache_refresh_team(p_team_id INTEGER) RETURNS VOID AS $$
DECLARE
    v_key  TEXT := '/api/teams/' || p_team_id;
    v_json JSONB;
BEGIN
    IF p_team_id IS NULL OR NOT cache_first_in_tx(v_key) THEN
        RETURN;
    END IF;
    v_json := json_team(p_team_id);
    IF v_json IS NULL THEN
        PERFORM cache_delete(v_key);       -- команду видалено
    ELSE
        PERFORM cache_set(v_key, v_json);
    END IF;
END;
$$ LANGUAGE plpgsql;

CREATE FUNCTION cache_refresh_match(p_match_id INTEGER) RETURNS VOID AS $$
DECLARE
    v_key  TEXT := '/api/matches/' || p_match_id;
    v_json JSONB;
BEGIN
    IF p_match_id IS NULL OR NOT cache_first_in_tx(v_key) THEN
        RETURN;
    END IF;
    v_json := json_match(p_match_id);
    IF v_json IS NULL THEN
        PERFORM cache_delete(v_key);       -- матч видалено
    ELSE
        PERFORM cache_set(v_key, v_json);
    END IF;
END;
$$ LANGUAGE plpgsql;

-- Списки: p_which — набір списків, які треба оновити
CREATE FUNCTION cache_refresh_lists(VARIADIC p_which TEXT[]) RETURNS VOID AS $$
DECLARE
    v_name TEXT;
BEGIN
    FOREACH v_name IN ARRAY p_which LOOP
        CONTINUE WHEN NOT cache_first_in_tx('/api/' || v_name);
        CASE v_name
            WHEN 'teams'       THEN PERFORM cache_set('/api/teams', json_teams());
            WHEN 'matches'     THEN PERFORM cache_set('/api/matches', json_matches());
            WHEN 'standings'   THEN PERFORM cache_set('/api/standings', json_standings());
            WHEN 'top-scorers' THEN PERFORM cache_set('/api/top-scorers', json_top_scorers());
        END CASE;
    END LOOP;
END;
$$ LANGUAGE plpgsql;

-- ---------------------------------------------------------------------
-- 3.5 Повне перезавантаження кешу (збережена процедура)
-- ---------------------------------------------------------------------
CREATE PROCEDURE cache_refresh_all() LANGUAGE plpgsql AS $$
DECLARE
    v_id   INTEGER;
    v_ok   BOOLEAN;
    v_note TEXT;
BEGIN
    -- очищення кешу прибирає ключі видалених об'єктів
    BEGIN
        v_ok := memcache_flush_all();
    EXCEPTION WHEN OTHERS THEN
        v_ok := false;
        v_note := SQLERRM;
    END;
    INSERT INTO cache_log (operation, cache_key, ok, note)
    VALUES ('flush', NULL, COALESCE(v_ok, false), v_note);

    FOR v_id IN SELECT team_id FROM team LOOP
        PERFORM cache_set('/api/teams/' || v_id, json_team(v_id));
    END LOOP;
    FOR v_id IN SELECT match_id FROM match LOOP
        PERFORM cache_set('/api/matches/' || v_id, json_match(v_id));
    END LOOP;
    PERFORM cache_set('/api/teams', json_teams());
    PERFORM cache_set('/api/matches', json_matches());
    PERFORM cache_set('/api/standings', json_standings());
    PERFORM cache_set('/api/top-scorers', json_top_scorers());
END;
$$;

-- ---------------------------------------------------------------------
-- 3.6 Тригери синхронізації БД і кешу.
-- CONSTRAINT TRIGGER ... DEFERRABLE INITIALLY DEFERRED спрацьовує
-- під час COMMIT. Якщо транзакцію відкочено (ROLLBACK або помилка),
-- тригер не виконується і memcached не змінюється — кеш не отримає
-- незафіксованих даних, хоча сам memcached транзакцій не підтримує.
-- ---------------------------------------------------------------------

-- Команда: її сторінка, її матчі та сторінки суперників (назва команди
-- входить до JSON матчів і розкладу суперників), усі списки
CREATE FUNCTION trg_cache_team() RETURNS trigger AS $$
DECLARE
    v_team INTEGER := CASE WHEN TG_OP = 'DELETE' THEN OLD.team_id ELSE NEW.team_id END;
    r      RECORD;
BEGIN
    PERFORM cache_refresh_team(v_team);
    IF TG_OP = 'UPDATE' THEN
        FOR r IN SELECT match_id, home_team_id, away_team_id FROM match
                 WHERE v_team IN (home_team_id, away_team_id) LOOP
            PERFORM cache_refresh_match(r.match_id);
            PERFORM cache_refresh_team(r.home_team_id);
            PERFORM cache_refresh_team(r.away_team_id);
        END LOOP;
    END IF;
    PERFORM cache_refresh_lists('teams', 'matches', 'standings', 'top-scorers');
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

-- Стадіон: сторінки матчів на ньому, сторінки команд-учасниць, список матчів
CREATE FUNCTION trg_cache_stadium() RETURNS trigger AS $$
DECLARE
    v_stadium INTEGER := CASE WHEN TG_OP = 'DELETE' THEN OLD.stadium_id ELSE NEW.stadium_id END;
    r RECORD;
BEGIN
    FOR r IN SELECT match_id, home_team_id, away_team_id FROM match WHERE stadium_id = v_stadium LOOP
        PERFORM cache_refresh_match(r.match_id);
        PERFORM cache_refresh_team(r.home_team_id);
        PERFORM cache_refresh_team(r.away_team_id);
    END LOOP;
    PERFORM cache_refresh_lists('matches');
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

-- Гравець: стара й нова команда, матчі за його участю, списки
CREATE FUNCTION trg_cache_player() RETURNS trigger AS $$
DECLARE
    v_player INTEGER := CASE WHEN TG_OP = 'DELETE' THEN OLD.player_id ELSE NEW.player_id END;
    v_id     INTEGER;
BEGIN
    IF TG_OP <> 'INSERT' THEN PERFORM cache_refresh_team(OLD.team_id); END IF;
    IF TG_OP <> 'DELETE' THEN PERFORM cache_refresh_team(NEW.team_id); END IF;
    FOR v_id IN SELECT match_id FROM match_player WHERE player_id = v_player LOOP
        PERFORM cache_refresh_match(v_id);
    END LOOP;
    PERFORM cache_refresh_lists('teams', 'top-scorers');
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

-- Матч: його сторінка, сторінки команд (старих і нових), списки
CREATE FUNCTION trg_cache_match() RETURNS trigger AS $$
BEGIN
    IF TG_OP <> 'INSERT' THEN
        PERFORM cache_refresh_match(OLD.match_id);
        PERFORM cache_refresh_team(OLD.home_team_id);
        PERFORM cache_refresh_team(OLD.away_team_id);
    END IF;
    IF TG_OP <> 'DELETE' THEN
        PERFORM cache_refresh_match(NEW.match_id);
        PERFORM cache_refresh_team(NEW.home_team_id);
        PERFORM cache_refresh_team(NEW.away_team_id);
    END IF;
    PERFORM cache_refresh_lists('matches', 'standings', 'top-scorers');
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

-- Склад на матч: сторінка матчу
CREATE FUNCTION trg_cache_match_player() RETURNS trigger AS $$
BEGIN
    PERFORM cache_refresh_match(CASE WHEN TG_OP = 'DELETE' THEN OLD.match_id ELSE NEW.match_id END);
    IF TG_OP = 'UPDATE' THEN PERFORM cache_refresh_match(OLD.match_id); END IF;
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

-- Гол: сторінка матчу і список бомбардирів
CREATE FUNCTION trg_cache_goal() RETURNS trigger AS $$
BEGIN
    PERFORM cache_refresh_match(CASE WHEN TG_OP = 'DELETE' THEN OLD.match_id ELSE NEW.match_id END);
    IF TG_OP = 'UPDATE' THEN PERFORM cache_refresh_match(OLD.match_id); END IF;
    PERFORM cache_refresh_lists('top-scorers');
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

CREATE CONSTRAINT TRIGGER trg_cache_sync AFTER INSERT OR UPDATE OR DELETE ON team
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION trg_cache_team();
CREATE CONSTRAINT TRIGGER trg_cache_sync AFTER INSERT OR UPDATE OR DELETE ON stadium
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION trg_cache_stadium();
CREATE CONSTRAINT TRIGGER trg_cache_sync AFTER INSERT OR UPDATE OR DELETE ON player
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION trg_cache_player();
CREATE CONSTRAINT TRIGGER trg_cache_sync AFTER INSERT OR UPDATE OR DELETE ON match
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION trg_cache_match();
CREATE CONSTRAINT TRIGGER trg_cache_sync AFTER INSERT OR UPDATE OR DELETE ON match_player
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION trg_cache_match_player();
CREATE CONSTRAINT TRIGGER trg_cache_sync AFTER INSERT OR UPDATE OR DELETE ON goal
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION trg_cache_goal();
