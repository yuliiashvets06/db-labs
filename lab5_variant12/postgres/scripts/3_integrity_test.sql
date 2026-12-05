-- Перевірка тригерів цілісності (етапи 5–6). Кожна дія має бути відхилена.
\set ON_ERROR_STOP 0
\set VERBOSITY terse

\echo '--- 1. Гол у матчі, який ще не зіграно'
INSERT INTO match_player VALUES (8, (SELECT player_id FROM player WHERE last_name = 'Кучер'));
INSERT INTO goal (match_id, player_id, minute) VALUES (8, (SELECT player_id FROM player WHERE last_name = 'Кучер'), 10);
DELETE FROM match_player WHERE match_id = 8;

\echo '--- 2. Зайвий гол: Шахтар у матчі 1 забив 3, а внесено вже 3'
INSERT INTO goal (match_id, player_id, minute) VALUES (1, (SELECT player_id FROM player WHERE last_name = 'Мороз'), 85);

\echo '--- 3. Рахунок менший за кількість внесених голів'
UPDATE match SET home_score = 1 WHERE match_id = 1;

\echo '--- 4. Скасування рахунку матчу, у якому є голи'
UPDATE match SET home_score = NULL, away_score = NULL WHERE match_id = 1;

\echo '--- 5. Гравець іншої команди у складі на матч'
INSERT INTO match_player VALUES (1, (SELECT player_id FROM player WHERE last_name = 'Петрів'));

\echo '--- 6. Команда грає двічі в один день (EXCLUDE)'
INSERT INTO match (match_date, home_team_id, away_team_id, stadium_id) VALUES (DATE '2026-08-01', 3, 1, 4);

\echo '--- Перевірка: дані не змінилися'
SELECT match_id, home_score, away_score, (SELECT count(*) FROM goal g WHERE g.match_id = m.match_id) AS goals
FROM match m WHERE match_id IN (1, 8) ORDER BY 1;
