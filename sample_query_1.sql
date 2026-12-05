-- Запит 1. Дати змагань зазначеної команди, її противники та рахунок
-- Параметр: назва команди
SELECT m.match_date                                        AS "Дата",
       CASE WHEN m.home_team_id = t.team_id
            THEN 'вдома' ELSE 'на виїзді' END              AS "Де",
       opp.name                                            AS "Противник",
       s.name || ' (' || s.city || ')'                     AS "Стадіон",
       CASE WHEN m.home_score IS NULL THEN 'не зіграно'
            WHEN m.home_team_id = t.team_id
                 THEN m.home_score || ':' || m.away_score
            ELSE m.away_score || ':' || m.home_score END   AS "Рахунок (команда : противник)"
FROM team t
JOIN match   m   ON t.team_id IN (m.home_team_id, m.away_team_id)
JOIN team    opp ON opp.team_id = CASE WHEN m.home_team_id = t.team_id
                                       THEN m.away_team_id ELSE m.home_team_id END
JOIN stadium s   ON s.stadium_id = m.stadium_id
WHERE t.name = 'Шахтар'
ORDER BY m.match_date;
