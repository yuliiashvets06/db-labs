-- Запит 4. Гравець, який забив у турнірі найбільшу кількість м'ячів
-- (WITH TIES — якщо кілька гравців мають однаковий максимум, буде показано всіх)
SELECT p.last_name || ' ' || p.first_name  AS "Гравець",
       t.name                              AS "Команда",
       COUNT(*)                            AS "Забито м'ячів"
FROM goal g
JOIN player p ON p.player_id = g.player_id
JOIN team   t ON t.team_id   = p.team_id
GROUP BY p.player_id, p.last_name, p.first_name, t.name
ORDER BY COUNT(*) DESC
FETCH FIRST 1 ROWS WITH TIES;
