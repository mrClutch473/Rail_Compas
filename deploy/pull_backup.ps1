# Copies the latest server backup to .\backups (run weekly; keep a copy off the server).
param(
    [string]$Server = "root@111.88.80.169",
    [string]$Key = "$HOME\.ssh\client_vps",
    [string]$Dir = "backups"
)
$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force $Dir | Out-Null
$latest = ssh -i $Key $Server "ls -1t /opt/railcompas-backups/railcompas-*.dump | head -1"
if (-not $latest) { throw "no backups on the server" }
scp -i $Key "${Server}:$latest" $Dir
Write-Output "saved $Dir\$(Split-Path $latest -Leaf)"
