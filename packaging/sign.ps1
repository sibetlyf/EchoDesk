# Sign a copy and verify the embedded signer before updating the release checksum.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidatePattern('^[0-9a-fA-F]{40}$')][string]$Thumbprint,
    [switch]$AllowSelfSigned
)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$script = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'EchoDesk.iss') -Raw
$version = [regex]::Match($script, '#define AppVersion "([\d.]+)"').Groups[1].Value
if (!$version) {throw 'Missing app version'}
$name = "EchoDesk-Setup-$version-x64.exe"
$folder = Join-Path $root 'release'
$path = Join-Path $folder $name
$hashFile = Join-Path $folder 'SHA256.txt'
$hash = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash
if ((Get-Content -LiteralPath $hashFile -Raw).Trim() -ne "$hash  $name") {throw 'Installer changed'}
if ((Get-AuthenticodeSignature -LiteralPath $path).Status -ne 'NotSigned') {throw 'Expected unsigned installer'}
$cert = Get-ChildItem Cert:\CurrentUser\My -CodeSigningCert |
    Where-Object { $_.Thumbprint -eq $Thumbprint -and $_.HasPrivateKey -and $_.NotAfter -gt (Get-Date) }
if (!$cert) {throw 'No matching code signing identity'}
$copy = Join-Path $folder ('signing-' + [guid]::NewGuid().ToString('N') + '.exe')
try {
    Copy-Item -LiteralPath $path -Destination $copy
    Set-AuthenticodeSignature -FilePath $copy -Certificate $cert -HashAlgorithm SHA256 -IncludeChain Signer | Out-Null
    $signature = Get-AuthenticodeSignature -LiteralPath $copy
    if ($signature.SignerCertificate.Thumbprint -ne $Thumbprint) {throw 'Unexpected signer'}
    if ($signature.Status -ne 'Valid') {
        if (!$AllowSelfSigned -or $cert.Subject -ne $cert.Issuer -or $signature.Status -notin 'UnknownError','NotTrusted') {
            throw $signature.StatusMessage
        }
        Write-Warning 'Self-signed release. Independent digest and signature verification required before publishing.'
    }
    $digest = (Get-FileHash -LiteralPath $copy -Algorithm SHA256).Hash.ToLowerInvariant()
    Copy-Item -LiteralPath $copy -Destination $path -Force
    Set-Content -LiteralPath $hashFile -Encoding ascii -Value "$digest  $name"
    Write-Output "$name $((Get-Item -LiteralPath $path).Length) $digest"
} finally {
    if (Test-Path -LiteralPath $copy -PathType Leaf) {Remove-Item -LiteralPath $copy -Force}
}
