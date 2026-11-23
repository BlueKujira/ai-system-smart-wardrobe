param([switch]$Install, [switch]$Test, [switch]$VerifyLive, [switch]$NoBrowser, [int]$ApiPort=8001, [int]$UiPort=8501)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$docRoot=[Environment]::GetFolderPath('MyDocuments')
$backendDefault=Join-Path $docRoot 'Codex/.smart-wardrobe-lab7-env/Scripts/python.exe'
$uiDefault=Join-Path $docRoot 'Codex/.smart-wardrobe-ui-env/Scripts/python.exe'
function Find-LabPython {
    param([string]$Module,[string[]]$Candidates)
    foreach ($candidate in ($Candidates | Where-Object { $_ } | Select-Object -Unique)) {
        if (Test-Path -LiteralPath $candidate) {
            & $candidate -c "import importlib.util,sys; sys.exit(0 if importlib.util.find_spec('$Module') else 1)" 2>$null
            if ($LASTEXITCODE -eq 0) { return $candidate }
        }
    }
    return $null
}
if ($Install) {
    python -c "import sys; assert (3,10) <= sys.version_info[:2] <= (3,11), 'Use Python 3.10 or 3.11'"
    if ($LASTEXITCODE -ne 0) { throw 'Install Python 3.10 or 3.11 first.' }
    foreach ($envPython in @($backendDefault,$uiDefault)) {
        if (-not (Test-Path -LiteralPath $envPython)) {
            python -m venv (Split-Path (Split-Path $envPython))
            if ($LASTEXITCODE -ne 0) { throw 'Could not create environment.' }
        }
    }
    & $backendDefault -m pip install -r requirements-dev.txt
    if ($LASTEXITCODE -ne 0) { throw 'Backend installation failed.' }
    & $uiDefault -m pip install -r frontend/requirements-dev.txt
    if ($LASTEXITCODE -ne 0) { throw 'UI installation failed.' }
    Write-Host 'Installed. Run: .\start8.ps1'
    exit 0
}
$defaultPython=(Get-Command python -ErrorAction SilentlyContinue).Source
$backendPython=Find-LabPython -Module 'tensorflow' -Candidates @($env:BACKEND_PYTHON,$backendDefault,$defaultPython)
$uiPython=Find-LabPython -Module 'streamlit' -Candidates @($env:UI_PYTHON,$uiDefault,(Join-Path $env:USERPROFILE 'anaconda3/python.exe'),$backendPython,$defaultPython)
if (-not $backendPython -or -not $uiPython) { throw 'Dependencies missing. Run: .\start8.ps1 -Install' }
if ($Test) {
    & $backendPython -m pytest -m 'not live' tests -q
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    & $uiPython -m pytest tests_frontend -q
    exit $LASTEXITCODE
}
if ($VerifyLive) {
    $addresses=Join-Path $PSScriptRoot '.runtime/addresses.json'
    if (Test-Path -LiteralPath $addresses) {
        $env:API_URL=(Get-Content -LiteralPath $addresses -Raw | ConvertFrom-Json).api
    }
    & $uiPython -m scripts.verify_lab8
    exit $LASTEXITCODE
}
$launchArgs=@('scripts/run_lab8.py','--backend-python',$backendPython,'--ui-python',$uiPython,'--api-port',$ApiPort,'--ui-port',$UiPort)
if ($NoBrowser) { $launchArgs+='--no-browser' }
& $backendPython @launchArgs
