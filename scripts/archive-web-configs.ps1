# Only move standalone configuration files. Absolute roots and shared assets stay valid.
function Move-HistoricalWebConfigs([string]$ReleaseRoot) {
  $root = (Resolve-Path -LiteralPath $ReleaseRoot -ErrorAction Stop).Path
  if ((Get-Item -LiteralPath $root).Attributes -band [IO.FileAttributes]::ReparsePoint) {
    throw 'Unexpected web release junction.'
  }
  $keep = @()
  foreach ($marker in 'current.json','previous.json') {
    $path = Join-Path $root $marker
    if (Test-Path -LiteralPath $path) {
      $config = (Get-Content -LiteralPath $path -Raw -Encoding UTF8 | ConvertFrom-Json).caddyConfig
      if (-not $config) { throw 'Invalid web release pointer.' }
      $keep += [IO.Path]::GetFullPath($config)
    }
  }
  $archive = Join-Path $root 'archive'
  New-Item -ItemType Directory -Path $archive -Force | Out-Null
  if ((Get-Item -LiteralPath $archive).Attributes -band [IO.FileAttributes]::ReparsePoint) {
    throw 'Unexpected archive junction.'
  }
  $cold = Get-ChildItem -LiteralPath $root -File -Filter '*.Caddyfile' |
    Where-Object { $_.Name -cmatch '^\d{8}T\d{9}Z\.Caddyfile$' } |
    Sort-Object Name -Descending | Select-Object -Skip 10
  foreach ($file in $cold) {
    if ($file.FullName -in $keep -or $file.Attributes -band [IO.FileAttributes]::ReparsePoint) { continue }
    $destination = Join-Path $archive $file.Name
    if (Test-Path -LiteralPath $destination) { throw "Archive already exists: $destination" }
    Move-Item -LiteralPath $file.FullName -Destination $destination -ErrorAction Stop
  }
}
