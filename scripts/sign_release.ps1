[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^[A-Fa-f0-9]{40}$')]
    [string]$CertificateThumbprint,

    [Parameter(Mandatory = $true)]
    [ValidateNotNullOrEmpty()]
    [string]$SignerSubject,

    [string]$TimestampUrl = 'http://timestamp.digicert.com',
    [string]$SignToolPath = ''
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root 'dist\Autosorter.exe'

if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) {
    throw "Release executable not found: $exe. Run python build.py first."
}

if (-not $SignToolPath) {
    $signTool = Get-Command signtool.exe -ErrorAction SilentlyContinue
    if (-not $signTool) {
        throw 'signtool.exe was not found. Install the Windows SDK or pass -SignToolPath.'
    }
    $SignToolPath = $signTool.Source
}

# The certificate private key stays in the Windows certificate store or HSM.
# This script never accepts or reads a password or private-key file.
& $SignToolPath sign /sha1 $CertificateThumbprint /fd SHA256 /tr $TimestampUrl /td SHA256 $exe
if ($LASTEXITCODE -ne 0) {
    throw "Signing failed; signtool exit code: $LASTEXITCODE"
}

$hash = (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.ToLowerInvariant()
Set-Content -LiteralPath "$exe.sha256" -Value "$hash  Autosorter.exe" -Encoding ascii -NoNewline

$env:AUTOSORTER_SIGNER_SUBJECT = $SignerSubject
& python (Join-Path $root 'release_verify.py') --require-signature
if ($LASTEXITCODE -ne 0) {
    throw 'Strict release verification failed after signing. Do not publish this package.'
}

Write-Host 'Signing, checksum regeneration, and strict release verification passed.'
