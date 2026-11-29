#!/usr/bin/env sh
# First Let's Encrypt certificate for $DOMAIN (renewals are done by the certbot service),
# then nginx switches to HTTPS and Django to secure cookies, redirect and HSTS.
set -eu
cd "$(dirname "$0")/.."
COMPOSE="docker compose --env-file .env -f deploy/docker-compose.prod.yml"
DOMAIN=$(grep "^DOMAIN=" .env | cut -d= -f2)
[ -n "$DOMAIN" ] || { echo "set DOMAIN in .env"; exit 1; }

$COMPOSE run --rm --entrypoint certbot certbot certonly \
    --webroot -w /var/www/certbot -d "$DOMAIN" -d "www.$DOMAIN" \
    --agree-tos --register-unsafely-without-email --non-interactive </dev/null

set_var() {
    if grep -q "^$1=" .env; then sed -i "s|^$1=.*|$1=$2|" .env; else echo "$1=$2" >> .env; fi
}
set_var DJANGO_SECURE_SSL_REDIRECT true
set_var DJANGO_SECURE_COOKIES true
set_var DJANGO_HSTS_SECONDS 3600

$COMPOSE up -d --force-recreate nginx web </dev/null
