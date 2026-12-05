-- Оцінка ефективності (етап 8): 1000 повторень кожної операції
\set ON_ERROR_STOP 1
CREATE TEMP TABLE bench (test TEXT, ms NUMERIC);

DO $$
DECLARE t0 TIMESTAMPTZ; v TEXT; i INT; n CONSTANT INT := 1000;
BEGIN
    t0 := clock_timestamp();
    FOR i IN 1..n LOOP v := json_standings()::text; END LOOP;
    INSERT INTO bench VALUES ('Побудова JSON /api/standings у БД', extract(epoch FROM clock_timestamp() - t0) * 1000 / n);

    t0 := clock_timestamp();
    FOR i IN 1..n LOOP v := memcache_get('/api/standings'); END LOOP;
    INSERT INTO bench VALUES ('Читання /api/standings з кешу', extract(epoch FROM clock_timestamp() - t0) * 1000 / n);

    t0 := clock_timestamp();
    FOR i IN 1..n LOOP v := json_team(1)::text; END LOOP;
    INSERT INTO bench VALUES ('Побудова JSON /api/teams/1 у БД', extract(epoch FROM clock_timestamp() - t0) * 1000 / n);

    t0 := clock_timestamp();
    FOR i IN 1..n LOOP v := memcache_get('/api/teams/1'); END LOOP;
    INSERT INTO bench VALUES ('Читання /api/teams/1 з кешу', extract(epoch FROM clock_timestamp() - t0) * 1000 / n);

    t0 := clock_timestamp();
    FOR i IN 1..n LOOP v := json_match(7)::text; END LOOP;
    INSERT INTO bench VALUES ('Побудова JSON /api/matches/7 у БД', extract(epoch FROM clock_timestamp() - t0) * 1000 / n);

    t0 := clock_timestamp();
    FOR i IN 1..n LOOP v := memcache_get('/api/matches/7'); END LOOP;
    INSERT INTO bench VALUES ('Читання /api/matches/7 з кешу', extract(epoch FROM clock_timestamp() - t0) * 1000 / n);
END $$;

SELECT test AS "Операція", round(ms, 4) AS "Середній час, мс" FROM bench;
