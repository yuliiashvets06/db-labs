-- Запит 3. Ціна квитка на матч між вказаними командами
-- Параметри: назви двох команд (порядок «господар/гість» не важливий)
SELECT m.match_date     AS "Дата",
       h.name           AS "Господар",
       a.name           AS "Гість",
       s.name           AS "Стадіон",
       s.capacity       AS "Місткість",
       m.ticket_price   AS "Ціна квитка, грн"
FROM match m
JOIN team    h ON h.team_id = m.home_team_id
JOIN team    a ON a.team_id = m.away_team_id
JOIN stadium s ON s.stadium_id = m.stadium_id
WHERE (h.name, a.name) IN (('Динамо', 'Шахтар'), ('Шахтар', 'Динамо'))
ORDER BY m.match_date;
