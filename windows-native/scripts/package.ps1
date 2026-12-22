param([string]$Dotnet = 'dotnet')
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$publishRoot = Join-Path $root 'artifacts\portable'
$releaseRoot = Join-Path $root 'artifacts\release'
New-Item -ItemType Directory -Force -Path $publishRoot,$releaseRoot | Out-Null
foreach ($project in @('CodexStatus.Tray','CodexStatus.Hook','CodexStatus.ExecAdapter')) {
    & $Dotnet publish (Join-Path $root "src\$project\$project.csproj") -c Release -r win-x64 --self-contained true -o (Join-Path $publishRoot $project) --nologo
    if ($LASTEXITCODE -ne 0) { throw "Publish failed: $project" }
}
Copy-Item -Path (Join-Path $root 'packaging\*') -Destination $publishRoot -Force
Copy-Item -LiteralPath (Join-Path $root 'README.md'),(Join-Path $root 'CHANGELOG.md') -Destination $publishRoot -Force
$archive = Join-Path $releaseRoot 'CodexBeacon-Windows-Native-x64.zip'
Compress-Archive -Path (Join-Path $publishRoot '*') -DestinationPath $archive -Force
$hash = (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant()
Set-Content -LiteralPath (Join-Path $releaseRoot 'SHA256SUMS.txt') -Value "$hash  CodexBeacon-Windows-Native-x64.zip" -Encoding ascii
Write-Output $archive
