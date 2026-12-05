-- Перевірка синхронізації БД і кешу тригерами (етапи 3–4)
\set ON_ERROR_STOP 0

\echo '=== 1. UPDATE + COMMIT: зміна тренера команди 1 потрапляє в кеш'
SELECT memcache_get('/api/teams/1')::jsonb ->> 'coach' AS coach_in_cache_before;
UPDATE team SET coach_name = 'Тест Тренер' WHERE team_id = 1;
SELECT memcache_get('/api/teams/1')::jsonb ->> 'coach' AS coach_in_cache_after;
SELECT operation, cache_key, ok FROM cache_log
WHERE txid = (SELECT max(txid) FROM cache_log) ORDER BY log_id;

\echo '=== 2. До COMMIT кеш не змінюється (тригер відкладений)'
BEGIN;
UPDATE team SET coach_name = 'Олександр Мельник' WHERE team_id = 1;
SELECT memcache_get('/api/teams/1')::jsonb ->> 'coach' AS coach_in_cache_inside_tx;
COMMIT;
SELECT memcache_get('/api/teams/1')::jsonb ->> 'coach' AS coach_in_cache_after_commit;

\echo '=== 3. ROLLBACK: кеш і журнал кешу не змінюються'
SELECT count(*) AS log_rows_before FROM cache_log \gset
BEGIN;
UPDATE match SET home_score = 9 WHERE match_id = 1;
ROLLBACK;
SELECT memcache_get('/api/matches/1')::jsonb -> 'score' AS score_in_cache,
       (SELECT count(*) FROM cache_log) - :log_rows_before AS new_cache_operations;

\echo '=== 4. INSERT і DELETE: ключ нового матчу з’являється й зникає'
INSERT INTO match (match_date, home_team_id, away_team_id, stadium_id)
VALUES (DATE '2026-12-05', 1, 2, 1) RETURNING match_id AS new_match_id \gset
SELECT memcache_get('/api/matches/' || :new_match_id)::jsonb ->> 'ticket_price' AS price_in_cache;
DELETE FROM match WHERE match_id = :new_match_id;
SELECT memcache_get('/api/matches/' || :new_match_id) IS NULL AS key_removed;

\echo '=== 5. Дедуплікація: оновлення 13 гравців однією транзакцією'
UPDATE player SET first_name = first_name;
SELECT count(*) FILTER (WHERE operation = 'set') AS cache_sets_in_tx,
       count(DISTINCT cache_key) AS distinct_keys
FROM cache_log WHERE txid = (SELECT max(txid) FROM cache_log);
