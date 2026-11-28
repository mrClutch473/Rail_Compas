#!/usr/bin/env sh
# Restores the latest backup into a scratch database, compares row counts, drops it.
set -eu
cd "$(dirname "$0")/.."
COMPOSE="docker compose --env-file .env -f deploy/docker-compose.prod.yml"
latest=$(ls -1t "${BACKUP_DIR:-/opt/railcompas-backups}"/railcompas-*.dump | head -1)
echo "checking $latest"

$COMPOSE exec -T db dropdb -U railcompas --if-exists railcompas_check
$COMPOSE exec -T db createdb -U railcompas railcompas_check
$COMPOSE exec -T db pg_restore -U railcompas -d railcompas_check --no-owner < "$latest"
for t in offers_trip offers_pricesnapshot sync_syncjob catalog_route; do
    live=$($COMPOSE exec -T db psql -U railcompas -d railcompas -tAc "select count(*) from $t")
    copy=$($COMPOSE exec -T db psql -U railcompas -d railcompas_check -tAc "select count(*) from $t")
    echo "$t: live $live, backup $copy"
done
$COMPOSE exec -T db dropdb -U railcompas railcompas_check
