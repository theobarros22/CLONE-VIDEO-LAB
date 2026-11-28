param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$ArgsList
)
$exe = Join-Path $PSScriptRoot "..\.venv\Scripts\rea-video.exe"
if (!(Test-Path $exe)) {
    Write-Error "rea-video não encontrado em $exe. Rode a instalação no .venv primeiro."
    exit 1
}
& $exe @ArgsList
exit $LASTEXITCODE
