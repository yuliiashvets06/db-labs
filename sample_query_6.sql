-- Запит 6. Наймолодший учасник турніру
-- (учасник — гравець, який зіграв хоча б в одному матчі)
SELECT p.last_name || ' ' || p.first_name                        AS "Гравець",
       t.name                                                    AS "Команда",
       p.birth_date                                              AS "Дата народження",
       EXTRACT(YEAR FROM AGE(CURRENT_DATE, p.birth_date))::int   AS "Вік"
FROM player p
JOIN team t ON t.team_id = p.team_id
WHERE EXISTS (SELECT 1 FROM match_player mp WHERE mp.player_id = p.player_id)
ORDER BY p.birth_date DESC
FETCH FIRST 1 ROWS WITH TIES;
