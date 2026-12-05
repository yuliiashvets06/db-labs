FROM postgres:17-bookworm

# клієнт memcached для PostgreSQL з репозиторію PGDG
RUN apt-get update -y \
 && apt-get install -y --no-install-recommends postgresql-17-pgmemcache \
 && rm -rf /var/lib/apt/lists/*
