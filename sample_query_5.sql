-- Запит 5. Команди, які мають найкращу та найгіршу різницю забитих
-- та пропущених м'ячів (враховуються лише зіграні матчі)
WITH team_goals AS (
    SELECT t.team_id,
           t.name,
           COALESCE(SUM(CASE WHEN m.home_team_id = t.team_id
                             THEN m.home_score ELSE m.away_score END), 0) AS scored,
           COALESCE(SUM(CASE WHEN m.home_team_id = t.team_id
                             THEN m.away_score ELSE m.home_score END), 0) AS conceded
    FROM team t
    LEFT JOIN match m ON t.team_id IN (m.home_team_id, m.away_team_id)
                     AND m.home_score IS NOT NULL
    GROUP BY t.team_id, t.name
)
SELECT CASE WHEN scored - conceded = (SELECT MAX(scored - conceded) FROM team_goals)
            THEN 'найкраща' ELSE 'найгірша' END  AS "Різниця",
       name                                      AS "Команда",
       scored                                    AS "Забито",
       conceded                                  AS "Пропущено",
       scored - conceded                         AS "Різниця м'ячів"
FROM team_goals
WHERE scored - conceded IN ((SELECT MAX(scored - conceded) FROM team_goals),
                            (SELECT MIN(scored - conceded) FROM team_goals))
ORDER BY scored - conceded DESC;
