#!/usr/bin/env sh
# Runs in the backup container: one pg_dump a day, the last 7 kept.
set -eu
KEEP=7
# dumps include admin password hashes: root only
umask 077

while true; do
    file="/backups/railcompas-$(date +%F).dump"
    if [ ! -f "$file" ]; then
        # the page cache is rebuilt on its own, no point keeping it
        if pg_dump -Fc --exclude-table-data=django_cache -f "$file.part"; then
            mv "$file.part" "$file"
            echo "$(date -Iseconds) saved $file ($(du -h "$file" | cut -f1))"
        else
            rm -f "$file.part"
            echo "$(date -Iseconds) pg_dump failed" >&2
        fi
        ls -1t /backups/railcompas-*.dump 2>/dev/null | tail -n +$((KEEP + 1)) | xargs -r rm -f
    fi
    sleep 3600
done
