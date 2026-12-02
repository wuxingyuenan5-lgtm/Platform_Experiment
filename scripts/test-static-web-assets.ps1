$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'static-web-assets.ps1')
$fixture = Join-Path ([IO.Path]::GetTempPath()) ('web-assets-' + [guid]::NewGuid().ToString('N'))
$old = Join-Path $fixture '20261020T100000000Z'
$new = Join-Path $fixture '20261020T110000000Z'
$candidate = Join-Path $fixture 'candidate'
$candidateRelease = Join-Path $fixture 'published'
$shared = Join-Path $fixture 'shared'
New-Item -ItemType Directory -Path "$old/assets", "$new/assets", "$candidate/assets", "$candidate/images/gold-references", $candidateRelease -Force | Out-Null
[IO.File]::WriteAllText("$old/assets/chart-12345678.js", 'old chart')
[IO.File]::WriteAllText("$new/assets/chart-87654321.js", 'new chart')
[IO.File]::WriteAllText("$new/assets/config.js", 'mutable')
[IO.File]::WriteAllText("$candidate/assets/chart-87654321.js", 'new chart')
[IO.File]::WriteAllText("$candidate/images/gold-references/cot-period.png", 'gold original')
[IO.File]::WriteAllText("$candidate/index.html", 'new html')
Initialize-RetainedWebAssets -ReleaseRoot $fixture -AssetRoot $shared
Initialize-RetainedWebAssets -ReleaseRoot $fixture -AssetRoot $shared
foreach ($name in 'chart-12345678.js', 'chart-87654321.js') {
  if (-not (Test-Path -LiteralPath "$shared/assets/$name")) { throw "Missing retained asset: $name" }
}
if (Test-Path -LiteralPath "$shared/assets/config.js") { throw 'Mutable asset archived' }
[void](Copy-WebReleaseOutput -SourceRoot $candidate -ReleaseRoot $candidateRelease -AssetRoot $shared -RelativePath 'assets/chart-87654321.js')
if (Test-Path -LiteralPath "$candidateRelease/assets/chart-87654321.js") { throw 'Immutable asset copied into release tree' }
Copy-WebReleasePublicOutput -SourceRoot $candidate -ReleaseRoot $candidateRelease -AssetRoot $shared
$goldRelease = Join-Path $candidateRelease 'images/gold-references/cot-period.png'
$goldObjects = Get-ChildItem -LiteralPath (Join-Path $shared 'gold-originals') -File -Filter '*.png'
if ((@($goldObjects).Count -ne 1) -or -not (Test-Path -LiteralPath $goldRelease -PathType Leaf)) { throw 'Gold original was not stored and linked' }
if ((Get-FileHash -LiteralPath $goldRelease -Algorithm SHA256).Hash -ne (Get-FileHash -LiteralPath $goldObjects[0].FullName -Algorithm SHA256).Hash) { throw 'Gold hard-link bytes differ' }
$hardLinkList = & fsutil hardlink list $goldRelease 2>$null
if ($LASTEXITCODE -ne 0) { throw 'Cannot verify gold hard-link identity' }
$normalizedLinks = ($hardLinkList -join "`n").Replace('/', '\')
if ($normalizedLinks -notmatch [regex]::Escape($goldObjects[0].FullName.Substring(2))) { throw 'Gold release path is not linked to shared object' }
if ([IO.File]::ReadAllText("$candidateRelease/index.html") -ne 'new html') { throw 'Mutable release output was not copied' }
Copy-VersionedWebAsset -SourceRoot $new -AssetRoot $shared -RelativePath 'assets/chart-87654321.js'
[IO.File]::WriteAllText("$new/assets/chart-87654321.js", 'conflict')
$rejected = $false
try { Copy-VersionedWebAsset -SourceRoot $new -AssetRoot $shared -RelativePath 'assets/chart-87654321.js' } catch { $rejected = $true }
if (-not $rejected -or [IO.File]::ReadAllText("$shared/assets/chart-87654321.js") -ne 'new chart') { throw 'Immutable conflict not protected' }
$rejected = $false
try { Copy-VersionedWebAsset -SourceRoot $new -AssetRoot $shared -RelativePath 'assets/../../escape-12345678.js' } catch { $rejected = $true }
if (-not $rejected) { throw 'Path escape accepted' }
'PASS: retained releases, repeat initialization, shared-only immutable assets, hard-linked gold originals, mutable release output, immutable conflict, path escape'
