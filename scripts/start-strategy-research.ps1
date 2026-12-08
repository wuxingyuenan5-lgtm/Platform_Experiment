[CmdletBinding()]
param([ValidateSet('check','start')][string]$Action='check')
$ErrorActionPreference='Stop'
$ResearchRoot=Split-Path -Parent $PSScriptRoot
$ApiRoot=Join-Path $ResearchRoot 'platform-api'
$RuntimeRoot=Join-Path $ResearchRoot 'execution-runtime'
$ApiPython=Join-Path $ApiRoot '.venv\Scripts\python.exe'
$RuntimePython=Join-Path $RuntimeRoot '.venv\Scripts\python.exe'
$env:PYTHONUTF8='1'
if (-not (Test-Path -LiteralPath $ApiPython) -or -not (Test-Path -LiteralPath $RuntimePython)) {
  throw 'Use the project Python environments before research startup.'
}
Push-Location $ApiRoot
try {
  $PreflightJson = & $ApiPython (Join-Path $ApiRoot 'scripts\strategy_research_ops.py') check
  if ($LASTEXITCODE -ne 0) { throw 'Database preflight failed.' }
  $Preflight = $PreflightJson | ConvertFrom-Json
  if ($Preflight.migrationPending -isnot [bool]) { throw 'Migration preflight returned an invalid status.' }
  if ($Action -eq 'check') { Write-Output $PreflightJson }
  & $ApiPython -c "import pyarrow; print('PyArrow', pyarrow.__version__)"
  if ($LASTEXITCODE -ne 0) { throw 'Parquet dependency unavailable.' }
} finally { Pop-Location }
Push-Location $RuntimeRoot
try {
  $RuntimePreflight = @'
from app.config import get_settings

settings = get_settings()
assert not settings.live_write_enabled, "Live Write active"
assert settings.gateway_name == "bybit_mt5", "Real gateway required"
assert settings.mt5_primary_account_id in settings.mt5_accounts, "Fixed Worker account required"
assert settings.research_bybit_account_id in settings.bybit_accounts, "Select the configured Bybit request owner"
print("Runtime owner mapping verified")
'@
  $RuntimePreflight | & $RuntimePython -
  if ($LASTEXITCODE -ne 0) { throw 'Runtime owner preflight failed.' }
} finally { Pop-Location }
if ($Action -eq 'start') {
  # Never retake another checkout's ports or restart a live account owner.
  foreach ($ResearchPort in @(8000,8100,4373)) {
    if (Get-NetTCPConnection -State Listen -LocalPort $ResearchPort -ErrorAction SilentlyContinue) {
      throw "Port $ResearchPort already has an owner. Use its controlled maintenance procedure."
    }
  }
  Push-Location $ApiRoot
  try {
    if ($Preflight.migrationPending) {
      # A pending migration mutates the business SQLite during the managed launch.
      # Seal both catalogs first; failed startup leaves these recoverable artifacts.
      $ResearchBackup=Join-Path $ApiRoot ('data\backups\research-'+(Get-Date -Format 'yyyyMMddTHHmmssfff'))
      & $ApiPython (Join-Path $ApiRoot 'scripts\strategy_research_ops.py') backup --destination $ResearchBackup
      if ($LASTEXITCODE -ne 0) { throw 'Research backup failed; migration was not started.' }
      & $ApiPython (Join-Path $ApiRoot 'scripts\strategy_research_ops.py') verify-backup --destination $ResearchBackup
      if ($LASTEXITCODE -ne 0) { throw 'Research backup verification failed; migration was not started.' }
      $BusinessBackup=Join-Path $ResearchBackup 'business'
      & $ApiPython (Join-Path $ApiRoot 'scripts\strategy_research_ops.py') backup-business --destination $BusinessBackup
      if ($LASTEXITCODE -ne 0) { throw 'Business backup failed; migration was not started.' }
    }
  } finally { Pop-Location }
  $env:VG_RUNTIME_RESEARCH_CAPTURE_ENABLED='true'
  $env:VG_STRATEGY_RESEARCH_ENABLED='true'
  $env:VG_STRATEGY_RESEARCH_WORKER_ENABLED='true'
  $env:VG_STRATEGY_RESEARCH_PROJECTION_ENABLED='true'
  # The existing launcher owns all three processes and preserves its identity checks.
  & (Join-Path $PSScriptRoot 'dev-platform.ps1') -Action start
}

