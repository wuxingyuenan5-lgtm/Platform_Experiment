[CmdletBinding()]
param(
  [ValidateSet('All', 'Api', 'Runtime', 'Web', 'Docs', 'Data')]
  [string]$Scope = 'All',
  [string[]]$Tests,
  [switch]$SkipInstall,
  [switch]$SkipFrontend
)

$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $PSScriptRoot
$RuntimePath = Join-Path $RepoRoot 'execution-runtime'
$BackendPath = Join-Path $RepoRoot 'platform-api'
$FrontendPath = Join-Path $RepoRoot 'platform-web'
if ($Tests -and $Scope -notin @('Api', 'Runtime')) {
  throw '-Tests requires -Scope Api or Runtime.'
}
if ($SkipFrontend -and $Scope -eq 'Web') { throw 'Cannot skip the only requested check.' }

function Invoke-CheckedNative {
  param(
    [Parameter(Mandatory = $true)][string]$FilePath,
    [Parameter(Mandatory = $true)][string[]]$Arguments
  )

  & $FilePath @Arguments | Out-Host
  if ($LASTEXITCODE -ne 0) {
    throw "Command failed with exit code ${LASTEXITCODE}: $FilePath $($Arguments -join ' ')"
  }
}

function Get-ProjectPython {
  param([Parameter(Mandatory = $true)][string]$ProjectPath)

  $VenvPath = Join-Path $ProjectPath '.venv'
  $PythonPath = Join-Path $VenvPath 'Scripts\python.exe'

  if (-not (Test-Path $PythonPath)) {
    if ($SkipInstall) { throw "Project Python is missing: $PythonPath" }
    if (Get-Command py -ErrorAction SilentlyContinue) {
      Invoke-CheckedNative -FilePath 'py' -Arguments @('-3.12', '-m', 'venv', $VenvPath)
    }
    elseif (Get-Command python -ErrorAction SilentlyContinue) {
      Invoke-CheckedNative -FilePath 'python' -Arguments @('-m', 'venv', $VenvPath)
    }
    else {
      throw 'Python was not found. Install Python 3.12 first.'
    }
  }

  if (-not $SkipInstall) {
    Push-Location $ProjectPath
    try {
      Invoke-CheckedNative -FilePath $PythonPath -Arguments @('-m', 'pip', 'install', '--upgrade', 'pip')
      Invoke-CheckedNative -FilePath $PythonPath -Arguments @('-m', 'pip', 'install', '-e', '.[dev]')
    }
    finally {
      Pop-Location
    }
  }

  return $PythonPath
}

function Test-PythonProject {
  param(
    [Parameter(Mandatory = $true)][string]$Name,
    [Parameter(Mandatory = $true)][string]$ProjectPath
  )

  Write-Host "`n[$Name]" -ForegroundColor Cyan
  $PythonPath = Get-ProjectPython -ProjectPath $ProjectPath
  Push-Location $ProjectPath
  try {
    if ($Tests) {
      foreach ($test in $Tests) {
        if ($test -notmatch '^tests[\\/](?:[a-zA-Z0-9_]+[\\/])*test_[a-zA-Z0-9_]+\.py$' -or
            -not (Test-Path -LiteralPath $test -PathType Leaf)) {
          throw "Expected an existing tests/test_*.py file in $ProjectPath, got $test"
        }
      }
      Invoke-CheckedNative -FilePath $PythonPath -Arguments (@('-m', 'pytest', '-q') + $Tests)
    } else {
      Invoke-CheckedNative -FilePath $PythonPath -Arguments @('-m', 'ruff', 'check', 'app', 'tests')
      Invoke-CheckedNative -FilePath $PythonPath -Arguments @('-m', 'pytest')
    }
  }
  finally {
    Pop-Location
  }
}

if ($Scope -in @('All', 'Runtime')) {
  Test-PythonProject -Name 'Platform Execution Runtime' -ProjectPath $RuntimePath
}
if ($Scope -in @('All', 'Api', 'Data')) {
  if ($Scope -eq 'Data') {
    $Tests = @('tests/test_data_audit.py', 'tests/test_quality_center.py',
      'tests/test_research_etf_tracking.py', 'tests/test_research_etf_audit.py',
      'tests/test_personal_workspace.py')
  }
  Test-PythonProject -Name 'Platform API' -ProjectPath $BackendPath
}
if ($Scope -in @('All', 'Docs', 'Data')) {
  $Python = Join-Path $BackendPath '.venv\Scripts\python.exe'
  Push-Location $RepoRoot
  try {
    if ($Scope -ne 'Data') {
      foreach ($check in 'check-repository-structure', 'check-version-consistency', 'check-documentation-consistency') {
        Invoke-CheckedNative -FilePath $Python -Arguments @('-B', '-X', 'utf8', "scripts/$check.py")
      }
    }
    if ($Scope -ne 'Docs') {
      Invoke-CheckedNative -FilePath $Python -Arguments @('-B', '-X', 'utf8',
        'scripts/audit-product-data-owner-matrix.py', '--require-closed', '--require-openapi')
    }
  } finally { Pop-Location }
}

if ($Scope -in @('All', 'Web') -and -not $SkipFrontend) {
  Write-Host "`n[Frontend Type Check]" -ForegroundColor Cyan
  if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
    throw 'Node.js was not found. Install Node.js 20 or later first.'
  }
  if (-not (Get-Command corepack -ErrorAction SilentlyContinue)) {
    throw 'Corepack was not found.'
  }

  Push-Location $FrontendPath
  try {
    if (-not $SkipInstall) {
      Invoke-CheckedNative -FilePath 'corepack' -Arguments @('pnpm', 'install', '--frozen-lockfile')
    }
    Invoke-CheckedNative -FilePath 'corepack' -Arguments @('pnpm', 'type:check')
    Invoke-CheckedNative -FilePath 'corepack' -Arguments @('pnpm', 'type:check:full')
    Invoke-CheckedNative -FilePath 'node' -Arguments @('scripts/test-external-market-proxy.mjs')
  }
  finally {
    Pop-Location
  }
}

Write-Host "`nAll requested checks passed." -ForegroundColor Green
