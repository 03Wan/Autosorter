param(
    [Parameter(Mandatory = $true)]
    [string]$Tag,

    [string]$AssetPath = "dist/Autosorter.exe",
    [string]$Title = "",
    [string]$NotesFile = "",
    [switch]$PreRelease
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$asset = Resolve-Path -LiteralPath (Join-Path $root $AssetPath)
$checksum = "${asset}.sha256"
$archive = Join-Path $root "dist/Autosorter-windows-x64.zip"
$archiveChecksum = "$archive.sha256"

if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
    throw "GitHub CLI (gh) is required: https://cli.github.com/"
}

if ([string]::IsNullOrWhiteSpace($Title)) {
    $Title = $Tag
}

$releaseTags = @(& gh release list --repo "03Wan/Autosorter" --limit 100 --json tagName --jq '.[] | .tagName')
if ($LASTEXITCODE -ne 0) {
    throw "Unable to query GitHub Releases."
}
$releaseExists = $releaseTags -contains $Tag

if (-not $releaseExists) {
    $createArgs = @("release", "create", $Tag, "--repo", "03Wan/Autosorter", "--title", $Title)
    if ($NotesFile) {
        $createArgs += @("--notes-file", (Resolve-Path -LiteralPath (Join-Path $root $NotesFile)))
    }
    else {
        $createArgs += "--generate-notes"
    }
    if ($PreRelease) {
        $createArgs += "--prerelease"
    }
    & gh @createArgs
}

$uploadArgs = @("release", "upload", $Tag, $asset, "--repo", "03Wan/Autosorter", "--clobber")
if (Test-Path -LiteralPath $checksum) {
    $uploadArgs += $checksum
}
if (Test-Path -LiteralPath $archive) {
    $uploadArgs += $archive
}
if (Test-Path -LiteralPath $archiveChecksum) {
    $uploadArgs += $archiveChecksum
}
& gh @uploadArgs

Write-Host "Release: https://github.com/03Wan/Autosorter/releases/tag/$Tag"
