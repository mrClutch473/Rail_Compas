#!/usr/bin/env sh
# Server side of push_home_data.ps1: unpack raw answers into the scraper volume and import them.
set -eu
cd "$(dirname "$0")/.."
COMPOSE="docker compose --env-file .env -f deploy/docker-compose.prod.yml"
archive="$1"
source="${2:-onetwotrip}"

unpacked=$(mktemp -d)
tar -xzf "$archive" -C "$unpacked"
$COMPOSE cp "$unpacked/." web:/data/raw/
$COMPOSE exec -T -u root web chown -R app:app "/data/raw/$source" </dev/null
$COMPOSE exec -T web python manage.py import_raw "/data/raw/$source" </dev/null
rm -rf "$unpacked"
rm -f "$archive"
