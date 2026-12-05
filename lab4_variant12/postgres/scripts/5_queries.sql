-- Запити варіанта у вигляді збережених функцій
\echo '=== 1. Розклад команди «Шахтар»'
SELECT * FROM f_team_schedule('Шахтар');
\echo '=== 2. Гравці матчу 2026-08-15 у Києві'
SELECT * FROM f_match_players(DATE '2026-08-15', 'Київ');
\echo '=== 3. Ціна квитка Динамо – Шахтар'
SELECT * FROM f_ticket_price('Динамо', 'Шахтар');
\echo '=== 4. Найкращий бомбардир'
SELECT player, team, goals FROM f_top_scorers() WHERE place = 1;
\echo '=== 5. Найкраща та найгірша різниця м''ячів'
SELECT * FROM f_goal_diff_extremes();
\echo '=== 6. Наймолодший учасник'
SELECT * FROM f_youngest_participants();
\echo '=== 7. Призові місця'
SELECT * FROM f_prize_winners();
