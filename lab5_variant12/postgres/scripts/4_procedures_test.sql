-- Перевірка збережених процедур (етап 7) і синхронізації кешу після них.
-- Наприкінці всі зміни повертаються до початкового стану.
\set ON_ERROR_STOP 0
\set VERBOSITY terse

-- ідентифікатори для викликів процедур (CALL не допускає підзапитів в аргументах)
SELECT (SELECT player_id FROM player WHERE last_name = 'Литвин')  AS lytvyn,
       (SELECT player_id FROM player WHERE last_name = 'Мороз')   AS moroz,
       (SELECT player_id FROM player WHERE last_name = 'Дяченко') AS diachenko,
       (SELECT player_id FROM player WHERE last_name = 'Кучер')   AS kucher,
       (SELECT stadium_id FROM stadium WHERE name LIKE 'Ворскла%') AS vorskla_stadium \gset

\echo '=== 1. transfer_player: Литвин (Чорноморець) -> Карпати, №21'
CALL transfer_player(:lytvyn, 4, 21::smallint);
SELECT p.last_name, t.name AS team, p.shirt_number FROM player p JOIN team t USING (team_id) WHERE p.last_name = 'Литвин';
SELECT jsonb_path_query_array(memcache_get('/api/teams/4')::jsonb, '$.players[*].last_name') AS karpaty_players_in_cache;
\echo '--- помилки: та сама команда; зайнятий номер'
CALL transfer_player(:lytvyn, 4, 30::smallint);
CALL transfer_player(:moroz, 4, 17::smallint);

\echo '=== 2. reschedule_match: матч 8 -> 2026-11-29, НСК «Олімпійський»'
CALL reschedule_match(8, DATE '2026-11-29', 1);
SELECT match_id, old_date, new_date, old_stadium_id, new_stadium_id, old_price, new_price
FROM match_reschedule_log ORDER BY log_id DESC LIMIT 1;
SELECT memcache_get('/api/matches/8')::jsonb #>> '{stadium,name}' AS stadium_in_cache,
       memcache_get('/api/matches/8')::jsonb ->> 'ticket_price' AS price_in_cache;
\echo '--- помилки: зіграний матч; день, коли команда вже грає'
CALL reschedule_match(1, DATE '2026-12-01');
CALL reschedule_match(8, DATE '2026-08-01');

\echo '=== 3. record_match_result + add_goal: матч 8 зіграно 1:0'
CALL record_match_result(8, 1::smallint, 0::smallint);
CALL add_goal(8, :diachenko, 77::smallint);
\echo '--- помилка: другий гол Ворскли при рахунку 1:0'
CALL add_goal(8, :kucher, 88::smallint);
SELECT memcache_get('/api/matches/8')::jsonb -> 'goals' AS goals_in_cache;
SELECT s->>'team' AS team, s->>'points' AS points
FROM jsonb_array_elements(memcache_get('/api/standings')::jsonb) s WHERE s->>'team' = 'Ворскла';

\echo '=== Повернення початкового стану'
DELETE FROM goal WHERE match_id = 8;
DELETE FROM match_player WHERE match_id = 8;
UPDATE match SET home_score = NULL, away_score = NULL WHERE match_id = 8;
CALL reschedule_match(8, DATE '2026-11-28', :vorskla_stadium);
CALL transfer_player(:lytvyn, 6, 30::smallint);
DELETE FROM match_reschedule_log;
