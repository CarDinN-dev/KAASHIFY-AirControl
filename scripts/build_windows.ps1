param(
    [string]$InnoCompiler, [string]$Python = '.venv/Scripts/python.exe', [string]$SigningThumbprint,
    [ValidateSet('All','App','Installer','Package')][string]$Stage = 'All'
)
function Set-ReleaseSignature([string]$File) {
    if (-not $SigningThumbprint) { return }
    $cert = Get-Item -LiteralPath "Cert:\CurrentUser\My\$SigningThumbprint" -ErrorAction Stop
    $result = Set-AuthenticodeSignature -FilePath $File -Certificate $cert -HashAlgorithm SHA256
    if ($result.Status -ne 'Valid') { throw "Invalid signature on $File" }
}
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
Set-Location (Join-Path $PSScriptRoot '..')
if ($SigningThumbprint -and $Stage -ne 'All') { throw 'Local signing requires the complete build.' }
if (-not (Test-Path $python)) { throw 'Set up the pinned developer environment first. See DEVELOPMENT.md.' }
$modelHash = 'FBC2A30080C3C557093B5DDFC334698132EB341044CCEE322CCF8BCF3607CDE1'
if ((Get-FileHash 'aircontrol/models/hand_landmarker.task').Hash -ne $modelHash) {
    throw 'Bundled model SHA-256 does not match the recorded upstream asset.'
}
function Build-Installer {
    if (-not $InnoCompiler) {
        $InnoCompiler = @(
            (Join-Path $env:LOCALAPPDATA 'Programs/Inno Setup 6/ISCC.exe'),
            (Join-Path ${env:ProgramFiles(x86)} 'Inno Setup 6/ISCC.exe')
        ) | Where-Object { Test-Path $_ } | Select-Object -First 1
    }
    if (-not $InnoCompiler -or -not (Test-Path $InnoCompiler)) { throw 'Install Inno Setup 6 or pass -InnoCompiler.' }
    & $InnoCompiler 'packaging/AirControl.iss'
    Set-ReleaseSignature 'release/KAASHIFY-AirControl-Setup.exe'
}

function Build-Application {
    & $python 'scripts/make_icon.py'
    & $python -m PyInstaller --noconfirm --clean 'packaging/AirControl.spec'
    $distribution = 'dist/KAASHIFY-AirControl'
    Copy-Item -LiteralPath @('USER_GUIDE.md','LICENSE','THIRD_PARTY_LICENSES.md','CODE_SIGNING.md','PRIVACY.md','docs/SBOM.cdx.json') -Destination $distribution
    # Point the installed README's source-only assets and reports at the matching tag.
    $base = "https://github.com/CarDinN-dev/KAASHIFY-AirControl"
    $readme = Get-Content -Raw -LiteralPath README.md
    $version = [regex]::Match($readme, 'releases/download/v([0-9.]+)/').Groups[1].Value
    $readme = $readme -replace '(?<=[("])(aircontrol/assets/|docs/screenshots/|docs/window-gestures.svg)', "$base/raw/v$version/`$1"
    $readme = $readme -replace '\((docs/[^)]+\.md|BENCHMARKS.md|SECURITY.md|DEVELOPMENT.md|CHANGELOG.md)\)', "($base/blob/v$version/`$1)"
    Set-Content -Encoding utf8NoBOM -LiteralPath "$distribution/README.md" -Value $readme
    Copy-Item -LiteralPath 'third-party' -Destination $distribution -Recurse -Force
    Set-ReleaseSignature "$distribution/KAASHIFY-AirControl.exe"
}

if ($Stage -in 'All','App') { Build-Application }
if ($Stage -in 'All','Installer') { Build-Installer }
if ($Stage -notin 'All','Package') { return }
& $python 'scripts/zip_release.py'
Get-FileHash 'release/KAASHIFY-AirControl-Setup.exe','release/KAASHIFY-AirControl-Portable.zip' |
    ForEach-Object { "$($_.Hash.ToLowerInvariant())  $([IO.Path]::GetFileName($_.Path))" } |
    Set-Content -Encoding ascii 'release/SHA256SUMS.txt'
