-- Приклади змін, які мають виконувати організатори змагань.
-- Виконуються в транзакції з ROLLBACK, щоб не змінювати тестові дані.

BEGIN;

-- 1. Зміна складу команди: перехід гравця до іншої команди з новим номером
UPDATE player
SET team_id      = (SELECT team_id FROM team WHERE name = 'Карпати'),
    shirt_number = 21
WHERE last_name = 'Литвин' AND first_name = 'Кирило';

-- 2. Зміна складу команди: заявка нового гравця
INSERT INTO player (team_id, last_name, first_name, birth_date, shirt_number, position)
VALUES ((SELECT team_id FROM team WHERE name = 'Ворскла'),
        'Мельничук', 'Остап', '2005-03-03', 23, 'воротар');

-- 3. Перенесення змагання на іншу дату та стадіон
--    (тригер trg_match_price автоматично перераховує ціну квитка)
UPDATE match
SET match_date = DATE '2026-11-29',
    stadium_id = (SELECT stadium_id FROM stadium WHERE name = 'НСК «Олімпійський»')
WHERE match_date = DATE '2026-11-28'
  AND home_team_id = (SELECT team_id FROM team WHERE name = 'Ворскла');

SELECT m.match_date, h.name AS home, a.name AS away, s.name AS stadium, m.ticket_price
FROM match m
JOIN team h ON h.team_id = m.home_team_id
JOIN team a ON a.team_id = m.away_team_id
JOIN stadium s ON s.stadium_id = m.stadium_id
WHERE m.home_score IS NULL;

ROLLBACK;
