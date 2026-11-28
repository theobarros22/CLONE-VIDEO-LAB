$ErrorActionPreference = "Stop"
$ws = Split-Path -Parent $PSScriptRoot
Write-Host "Atualizando repositório rea-video..."
git -C "$ws\rea-video" pull --ff-only
Write-Host "Reinstalando pacote editável com [ocr,asr,dev]..."
uv pip install --python "$ws\.venv\Scripts\python.exe" -e "$ws\rea-video[ocr,asr,dev]"
Write-Host "Concluído!"
& "$ws\.venv\Scripts\rea-video.exe" --help | Select-Object -First 20
