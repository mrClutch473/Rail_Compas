# Sends what `python -m scraper batch` collected on this PC to the server and imports it (D-35).
param(
    [string]$Source = "onetwotrip",
    [string]$Server = "root@111.88.80.169",
    [string]$Key = "$HOME\.ssh\client_vps"
)
$ErrorActionPreference = "Stop"
if (-not (Test-Path "data\raw\$Source")) { throw "nothing collected in data\raw\$Source" }
$archive = "data\$Source-raw.tar.gz"
tar -czf $archive -C data\raw $Source
Write-Output "packed $((Get-Item $archive).Length / 1KB -as [int]) KB"
scp -i $Key $archive "${Server}:/tmp/home-raw.tar.gz"
ssh -i $Key $Server "cd /opt/railcompas && sh deploy/import_home_data.sh /tmp/home-raw.tar.gz $Source"
Remove-Item $archive
