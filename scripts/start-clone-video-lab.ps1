param(
    [int]$Port = 8795
)
$ws = Split-Path -Parent $PSScriptRoot
Write-Host "Iniciando CLONE VIDEO LAB Control Center em http://127.0.0.1:$Port ..."
& "$ws\.venv\Scripts\python.exe" "$ws\studio_server.py" --port $Port
