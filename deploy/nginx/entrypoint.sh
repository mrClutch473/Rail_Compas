#!/bin/sh
# HTTP only until certbot has issued the first certificate, then HTTPS with a redirect.
set -eu
if [ -f "/etc/letsencrypt/live/$DOMAIN/fullchain.pem" ]; then
    variant=https
else
    variant=http
fi
envsubst '$DOMAIN' < "/templates/$variant.conf" > /etc/nginx/conf.d/default.conf
echo "nginx: $variant for $DOMAIN"

# certificates are renewed in the certbot container; pick them up a few times a day
(while :; do sleep 21600; nginx -s reload; done) &
exec nginx -g "daemon off;"
