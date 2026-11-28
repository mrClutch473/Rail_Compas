# Restores a backup into the local Docker database (replaces its data).
# Without -File takes the newest .\backups\railcompas-*.dump.
param([string]$File)
$ErrorActionPreference = "Stop"
if (-not $File) {
    $File = (Get-ChildItem backups\railcompas-*.dump | Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName
}
Write-Output "restoring $File"
docker compose up -d db
docker compose stop web worker
docker compose cp $File db:/tmp/restore.dump
docker compose exec -T db pg_restore -U railcompas -d railcompas --clean --if-exists --no-owner /tmp/restore.dump
docker compose exec -T db rm /tmp/restore.dump
docker compose start web worker
docker compose exec -T web python manage.py clear_cache
Write-Output "done: local copy now matches the server backup"
