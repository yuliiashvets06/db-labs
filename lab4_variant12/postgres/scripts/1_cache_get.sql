-- Перегляд вмісту кешу: значення читаються з memcached через pgmemcache
\echo '=== Список ключів у журналі кешу (останнє успішне значення)'
SELECT DISTINCT cache_key FROM cache_log WHERE operation = 'set' AND ok ORDER BY 1;

\echo '=== /api/standings (з memcached)'
SELECT jsonb_pretty(memcache_get('/api/standings')::jsonb) AS standings;

\echo '=== /api/teams/1 (з memcached)'
SELECT jsonb_pretty(memcache_get('/api/teams/1')::jsonb) AS team_1;
