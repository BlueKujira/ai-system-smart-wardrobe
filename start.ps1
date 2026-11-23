param([switch]$Install, [switch]$Test, [switch]$TestApi, [switch]$VerifyLive, [switch]$CopyToken, [int]$Port = 8000, [string]$PythonPath = '')
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
# A short environment path avoids Windows MAX_PATH errors in TensorFlow headers.
$labPython = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'Codex/.smart-wardrobe-lab7-env/Scripts/python.exe'
if ($PythonPath) { $labPython = [System.IO.Path]::GetFullPath($PythonPath) }
if ($Install) {
    python -c "import sys; assert (3,10) <= sys.version_info[:2] <= (3,11), 'Use Python 3.10 or 3.11'"
    if ($LASTEXITCODE -ne 0) { throw 'Install Python 3.10 or 3.11 and retry.' }
    if (-not (Test-Path -LiteralPath $labPython)) { python -m venv (Split-Path (Split-Path $labPython)) }
    & $labPython -m pip install --upgrade pip
    if ($LASTEXITCODE -ne 0) { throw 'Could not update pip.' }
    & $labPython -m pip install -r requirements-dev.txt
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
    Write-Host 'Installed. Run: .\start.ps1'
    exit 0
}
if (-not (Test-Path -LiteralPath $labPython)) { throw 'First run: .\start.ps1 -Install' }
if ($TestApi) {
    & $labPython -m pytest tests/test_api.py tests/test_limiter.py tests/test_resilience.py -q
    exit $LASTEXITCODE
}
if ($VerifyLive) {
    & $labPython scripts/verify_live.py
    exit $LASTEXITCODE
}
if ($Test) {
    & $labPython -m pytest -m 'not live' -q
    exit $LASTEXITCODE
}
$secretFile = Join-Path $PSScriptRoot '.local-secrets.json'
if (-not (Test-Path -LiteralPath $secretFile)) {
    & $labPython -c "import json,secrets; from pathlib import Path; Path('.local-secrets.json').write_text(json.dumps({'predict':secrets.token_urlsafe(32),'readonly':secrets.token_urlsafe(32)}),encoding='utf-8')"
    if ($LASTEXITCODE -ne 0) { throw 'Could not create local credentials.' }
}
$localKeys = Get-Content -LiteralPath $secretFile -Raw | ConvertFrom-Json
if (-not $env:APP_DEMO_TOKEN) { $env:APP_DEMO_TOKEN = $localKeys.predict }
if (-not $env:APP_READONLY_TOKEN) { $env:APP_READONLY_TOKEN = $localKeys.readonly }
if ($CopyToken) {
    Set-Clipboard -Value $env:APP_DEMO_TOKEN
    Write-Host 'Token copied. Paste it into Authorize in Swagger; do not add Bearer manually.'
}
Write-Host "Swagger: http://127.0.0.1:$Port/docs"
Write-Host 'Stop the server with Ctrl+C. Tokens stay only in local settings.'
& $labPython -m uvicorn app.main:app --host 127.0.0.1 --port $Port --workers 1
