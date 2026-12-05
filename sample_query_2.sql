-- Запит 2. Номери та прізвища гравців команд, які брали участь у змаганні,
-- що проходило у вказаний день у вказаному місті
-- Параметри: дата, місто
SELECT t.name          AS "Команда",
       p.shirt_number  AS "Номер",
       p.last_name     AS "Прізвище",
       p.first_name    AS "Ім'я"
FROM match m
JOIN stadium      s  ON s.stadium_id = m.stadium_id
JOIN match_player mp ON mp.match_id  = m.match_id
JOIN player       p  ON p.player_id  = mp.player_id
JOIN team         t  ON t.team_id    = p.team_id
WHERE m.match_date = DATE '2026-08-15'
  AND s.city = 'Київ'
ORDER BY t.name, p.shirt_number;
