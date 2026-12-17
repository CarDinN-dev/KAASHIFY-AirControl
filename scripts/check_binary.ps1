param([Parameter(Mandatory)][string]$Path, [switch]$RequireSigned)
$ErrorActionPreference = 'Stop'
$source = Get-Content -Raw -LiteralPath "$PSScriptRoot/../aircontrol/__init__.py"
if ($source -notmatch '(?m)^VERSION = "(\d+\.\d+\.\d+)"\r?$') { throw 'Missing product version.' }
$version = $Matches[1]
$info = (Get-Item -LiteralPath $Path).VersionInfo
if ($info.CompanyName.Trim() -cne 'KAASHIFY' -or $info.ProductName.Trim() -cne 'KAASHIFY AirControl' -or
    $info.LegalCopyright.Trim() -cne '© 2026 KAASHIFY' -or $info.ProductVersion.Trim() -cne $version -or
    $info.FileVersion.Trim() -cne $version -or $info.ProductVersionRaw.ToString() -ne "$version.0") {
    throw "Unexpected product metadata in $Path. Expected KAASHIFY AirControl $version."
}
if ($RequireSigned) {
    $signature = Get-AuthenticodeSignature -LiteralPath $Path
    if ($signature.Status -ne 'Valid' -or $signature.SignatureType -ne 'Authenticode' -or
        -not $signature.TimeStamperCertificate -or
        $signature.SignerCertificate.GetNameInfo('SimpleName', $false) -cne 'SignPath Foundation') {
        throw "Expected a valid, timestamped SignPath Foundation signature on $Path."
    }
}
Write-Output $version
