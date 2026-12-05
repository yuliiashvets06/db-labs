-- Перевірка обмежень цілісності: кожна команда (крім 9) має завершитися помилкою.
-- Запуск у psql: \i /repo/constraints_test.sql
\set ON_ERROR_STOP 0
\echo '--- 1. команда грає двічі в один день (господар + гість)'
INSERT INTO match (match_date, home_team_id, away_team_id, stadium_id, ticket_price)
SELECT '2026-08-01', (SELECT team_id FROM team WHERE name='Полісся'), (SELECT team_id FROM team WHERE name='Шахтар'), 1, 100;
\echo '--- 2. команда грає сама з собою'
INSERT INTO match (match_date, home_team_id, away_team_id, stadium_id, ticket_price) VALUES ('2026-12-01', 1, 1, 1, 100);
\echo '--- 3. гол гравця, який не грав у матчі'
INSERT INTO goal (match_id, player_id, minute) SELECT 1, player_id, 50 FROM player WHERE last_name='Литвин';
\echo '--- 4. неіснуюче амплуа'
INSERT INTO player (team_id, last_name, first_name, birth_date, shirt_number, position) VALUES (1,'Тест','Тест','2000-01-01',50,'тренер');
\echo '--- 5. повтор номера в команді'
INSERT INTO player (team_id, last_name, first_name, birth_date, shirt_number, position) VALUES (1,'Тест','Тест','2000-01-01',9,'нападник');
\echo '--- 6. видалення команди, що має гравців'
DELETE FROM team WHERE name='Карпати';
\echo '--- 7. лише половина рахунку'
UPDATE match SET home_score = 1 WHERE home_score IS NULL;
\echo '--- 8. гравець не з команд матчу у складі на матч (тригер)'
INSERT INTO match_player (match_id, player_id) SELECT 1, player_id FROM player WHERE last_name = 'Петрів';
\echo '--- 9. каскадне видалення матчу (склад і голи видаляються разом з ним)'
BEGIN; DELETE FROM match WHERE match_id = 1; SELECT (SELECT count(*) FROM match_player) mp, (SELECT count(*) FROM goal) g; ROLLBACK;
