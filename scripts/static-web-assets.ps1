function Copy-VersionedWebAsset {
  param(
    [Parameter(Mandatory)][string]$SourceRoot,
    [Parameter(Mandatory)][string]$AssetRoot,
    [Parameter(Mandatory)][string]$RelativePath,
    [switch]$TrustExisting
  )
  $relative = $RelativePath.Replace('\', '/')
  if ($relative.Split('/') -contains '..') { throw "Invalid Web asset path: $RelativePath" }
  if ($relative -notmatch '^assets/.+-[a-f0-9]{8}(-[0-9]+)?\.[^/]+$') { return }
  $sourceBase = [IO.Path]::GetFullPath($SourceRoot)
  $assetBase = [IO.Path]::GetFullPath($AssetRoot)
  $source = [IO.Path]::GetFullPath((Join-Path $sourceBase $relative))
  $destination = [IO.Path]::GetFullPath((Join-Path $assetBase $relative))
  if (-not $source.StartsWith($sourceBase + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase) -or
      -not $destination.StartsWith($assetBase + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
    throw "Versioned Web asset path is outside its root: $RelativePath"
  }
  if (Test-Path -LiteralPath $destination -PathType Leaf) {
    if ($TrustExisting) { return }
    if ((Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash -ne
        (Get-FileHash -LiteralPath $destination -Algorithm SHA256).Hash) {
      throw "Immutable Web asset name has conflicting content: $RelativePath"
    }
    return
  }
  New-Item -ItemType Directory -Path (Split-Path -Parent $destination) -Force | Out-Null
  $temporary = "$destination.$([guid]::NewGuid().ToString('N')).tmp"
  Copy-Item -LiteralPath $source -Destination $temporary
  Move-Item -LiteralPath $temporary -Destination $destination -Force
}

function Copy-WebGoldReference {
  param(
    [Parameter(Mandatory)][string]$Source,
    [Parameter(Mandatory)][string]$Destination,
    [Parameter(Mandatory)][string]$ObjectRoot
  )

  $hash = (Get-FileHash -LiteralPath $Source -Algorithm SHA256).Hash.ToLowerInvariant()
  $objectPath = Join-Path $ObjectRoot ($hash + '.png')
  if (-not (Test-Path -LiteralPath $objectPath -PathType Leaf)) {
    New-Item -ItemType Directory -Path $ObjectRoot -Force | Out-Null
    $temporary = "$objectPath.$([guid]::NewGuid().ToString('N')).tmp"
    try {
      Copy-Item -LiteralPath $Source -Destination $temporary
      try { [IO.File]::Move($temporary, $objectPath) }
      catch [IO.IOException] {
        if (-not (Test-Path -LiteralPath $objectPath -PathType Leaf)) { throw }
      }
    } finally {
      if (Test-Path -LiteralPath $temporary -PathType Leaf) { Remove-Item -LiteralPath $temporary }
    }
  }
  if ((Get-FileHash -LiteralPath $objectPath -Algorithm SHA256).Hash -ne $hash) {
    throw "Gold reference object hash conflict: $Source"
  }

  New-Item -ItemType HardLink -Path $Destination -Target $objectPath -ErrorAction Stop | Out-Null
}

function Copy-WebReleasePublicOutput {
  param(
    [Parameter(Mandatory)][string]$SourceRoot,
    [Parameter(Mandatory)][string]$ReleaseRoot,
    [Parameter(Mandatory)][string]$AssetRoot
  )

  foreach ($item in Get-ChildItem -LiteralPath $SourceRoot -Force) {
    if ($item.Name -in @('assets', 'manifest.json')) { continue }
    if ($item.Name -ne 'images' -or -not $item.PSIsContainer) {
      Copy-Item -LiteralPath $item.FullName -Destination $ReleaseRoot -Recurse -Force
      continue
    }

    $imageRoot = Join-Path $ReleaseRoot 'images'
    New-Item -ItemType Directory -Path $imageRoot -Force | Out-Null
    foreach ($image in Get-ChildItem -LiteralPath $item.FullName -Force) {
      if ($image.Name -ne 'gold-references' -or -not $image.PSIsContainer) {
        Copy-Item -LiteralPath $image.FullName -Destination $imageRoot -Recurse -Force
        continue
      }

      $referenceRoot = Join-Path $imageRoot 'gold-references'
      New-Item -ItemType Directory -Path $referenceRoot -Force | Out-Null
      $objectRoot = Join-Path $AssetRoot 'gold-originals'
      foreach ($reference in Get-ChildItem -LiteralPath $image.FullName -Force) {
        if ($reference.PSIsContainer -or $reference.Extension -ne '.png') {
          Copy-Item -LiteralPath $reference.FullName -Destination $referenceRoot -Recurse -Force
          continue
        }
        Copy-WebGoldReference -Source $reference.FullName -Destination (Join-Path $referenceRoot $reference.Name) -ObjectRoot $objectRoot
      }
    }
  }
}

function Copy-WebReleaseOutput {
  param(
    [Parameter(Mandatory)][string]$SourceRoot,
    [Parameter(Mandatory)][string]$ReleaseRoot,
    [Parameter(Mandatory)][string]$AssetRoot,
    [Parameter(Mandatory)][string]$RelativePath
  )
  $relative = $RelativePath.Replace('\', '/')
  if ($relative.Split('/') -contains '..') { throw "Invalid Web output path: $RelativePath" }
  $source = Join-Path $SourceRoot $RelativePath
  if (-not (Test-Path -LiteralPath $source -PathType Leaf)) {
    throw "Manifest-listed Platform Web output is missing: $RelativePath"
  }

  # Caddy serves immutable hashed assets directly from the shared store. Do not
  # write a second copy into every timestamped release; the shared helper keeps
  # the first content and rejects an immutable-name collision.
  if ($relative -match '^assets/.+-[a-f0-9]{8}(-[0-9]+)?\.[^/]+$') {
    Copy-VersionedWebAsset -SourceRoot $SourceRoot -AssetRoot $AssetRoot -RelativePath $RelativePath
    return $false
  }

  $destination = Join-Path $ReleaseRoot $RelativePath
  New-Item -ItemType Directory -Path (Split-Path -Parent $destination) -Force | Out-Null
  Copy-Item -LiteralPath $source -Destination $destination -Force
  return $true
}

function Initialize-RetainedWebAssets {
  param(
    [Parameter(Mandatory)][string]$ReleaseRoot,
    [Parameter(Mandatory)][string]$AssetRoot
  )
  $seedMarker = Join-Path $AssetRoot '.retained-assets-seeded'
  if (Test-Path -LiteralPath $seedMarker -PathType Leaf) { return }
  $seen = [Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
  # Existing immutable names are already shared; never duplicate each release tree.
  $releases = Get-ChildItem -LiteralPath $ReleaseRoot -Directory |
    Where-Object { $_.Name -match '^\d{8}T\d{9}Z$' } | Sort-Object Name -Descending
  foreach ($release in $releases) {
    $assets = Join-Path $release.FullName 'assets'
    if (-not (Test-Path -LiteralPath $assets -PathType Container)) { continue }
    foreach ($file in Get-ChildItem -LiteralPath $assets -File -Recurse) {
      $relative = $file.FullName.Substring($release.FullName.Length + 1)
      if (-not $seen.Add($relative)) { continue }
      Copy-VersionedWebAsset -SourceRoot $release.FullName -AssetRoot $AssetRoot -RelativePath $relative -TrustExisting
    }
  }
  New-Item -ItemType Directory -Path $AssetRoot -Force | Out-Null
  [IO.File]::WriteAllText($seedMarker, [DateTimeOffset]::UtcNow.ToString('o'))
}
