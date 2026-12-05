-- Запит 7. Команди, які зайняли призові місця
-- Очки: перемога — 3, нічия — 1, поразка — 0.
-- При рівності очок — за різницею м'ячів, потім за кількістю забитих.
WITH results AS (
    SELECT t.team_id,
           t.name,
           CASE WHEN m.home_team_id = t.team_id THEN m.home_score ELSE m.away_score END AS gf,
           CASE WHEN m.home_team_id = t.team_id THEN m.away_score ELSE m.home_score END AS ga
    FROM team t
    JOIN match m ON t.team_id IN (m.home_team_id, m.away_team_id)
    WHERE m.home_score IS NOT NULL
),
standings AS (
    SELECT name,
           COUNT(*)                                         AS played,
           SUM(CASE WHEN gf > ga THEN 3
                    WHEN gf = ga THEN 1 ELSE 0 END)          AS points,
           SUM(gf) - SUM(ga)                                AS goal_diff,
           SUM(gf)                                          AS goals_for
    FROM results
    GROUP BY team_id, name
),
ranked AS (
    SELECT standings.*,
           RANK() OVER (ORDER BY points DESC, goal_diff DESC, goals_for DESC) AS place
    FROM standings
)
SELECT place      AS "Місце",
       name       AS "Команда",
       played     AS "Ігор",
       points     AS "Очки",
       goal_diff  AS "Різниця м'ячів"
FROM ranked
WHERE place <= 3
ORDER BY place;
