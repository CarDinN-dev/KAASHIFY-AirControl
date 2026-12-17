param([switch]$Screenshots, [switch]$Headless, [switch]$PortableOnly, [switch]$RequireSigned)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$work = Join-Path $root ('build/release-verification/' + [guid]::NewGuid().ToString('N'))
$release = Join-Path $root 'release'
$install = Join-Path $work 'installed'
$portable = Join-Path $work 'portable'
$exe = 'KAASHIFY-AirControl.exe'
$appId = '{9EBA4949-860A-4F5B-8CDF-D4500D81C7A4}_is1'
$registry = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\$appId"
$startMenu = Join-Path ([Environment]::GetFolderPath('Programs')) 'KAASHIFY AirControl.lnk'
$desktop = Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) 'KAASHIFY AirControl.lnk'
$modelHash = 'FBC2A30080C3C557093B5DDFC334698132EB341044CCEE322CCF8BCF3607CDE1'

function Invoke-AndCheck($Executable, $Arguments) {
    $process = Start-Process -FilePath $Executable -ArgumentList $Arguments -PassThru -Wait -WindowStyle Hidden
    if ($process.ExitCode) {
        throw "$([IO.Path]::GetFileName($Executable)) exited with $($process.ExitCode). See $work."
    }
}

function Test-Shortcuts($Folder) {
    $icon = Join-Path $Folder 'KAASHIFY-AirControl.ico'
    if ((Get-FileHash -LiteralPath $icon).Hash -ne (Get-FileHash -LiteralPath (Join-Path $root 'aircontrol/assets/icon.ico')).Hash) {
        throw 'The installed shortcut icon differs from the KAASHIFY mark.'
    }
    $links = New-Object -ComObject WScript.Shell
    $shell = New-Object -ComObject Shell.Application
    foreach ($path in @($startMenu, $desktop)) {
        $link = $links.CreateShortcut($path)
        $item = $shell.NameSpace((Split-Path $path)).ParseName((Split-Path $path -Leaf))
        if ($link.TargetPath -ne (Join-Path $Folder $exe) -or $link.IconLocation -ne "$icon,0" -or
            $item.ExtendedProperty('System.AppUserModel.ID') -ne 'KAASHIFY.AirControl') {
            throw "Unexpected target, taskbar identity or icon for $path."
        }
    }
}

function Test-App($Folder, $Name, $Extra = '') {
    $app = Join-Path $Folder $exe
    & "$PSScriptRoot/check_binary.ps1" -Path $app -RequireSigned:$RequireSigned
    if ($RequireSigned -and (Get-FileHash -LiteralPath $app).Hash -ne
        (Get-FileHash -LiteralPath "$root/dist/KAASHIFY-AirControl/$exe").Hash) {
        throw "The $Name executable differs from the signed build."
    }
    foreach ($file in @('LICENSE','THIRD_PARTY_LICENSES.md','USER_GUIDE.md','CODE_SIGNING.md','PRIVACY.md','third-party/qt/LGPL-3.0-only.txt',
                         'third-party/wheels/mediapipe/licenses/NOTICE')) {
        if ((Get-FileHash -LiteralPath (Join-Path $Folder $file)).Hash -ne
            (Get-FileHash -LiteralPath (Join-Path $root $file)).Hash) { throw "Invalid $file in $Name." }
    }
    $report = Join-Path $work "$Name-smoke.txt"
    $data = Join-Path $work "$Name-settings"
    $model = Join-Path $Folder '_internal/aircontrol/models/hand_landmarker.task'
    if ((Get-FileHash -LiteralPath $model).Hash -ne $modelHash) { throw "Invalid bundled model in $Name." }
    $expected = 'emergency-stop event passed'
    if ($Headless) {
        $env:QT_QPA_PLATFORM = 'offscreen'
        $Extra += ' --no-native-test'
        $expected = 'CPU model initialized'
    }
    Invoke-AndCheck (Join-Path $Folder $exe) "--self-test `"$report`" --data-directory `"$data`" $Extra"
    if ((Get-Content -Raw -LiteralPath $report) -notmatch $expected) {
        throw "App validation failed. See $report."
    }
    Get-Content -LiteralPath $report
}

if (-not $PortableOnly -and ((Test-Path -LiteralPath $registry) -or (Test-Path -LiteralPath $startMenu) -or
    (Test-Path -LiteralPath $desktop))) {
    throw 'An existing AirControl installation or shortcut was detected. Use a separate Windows test account.'
}

New-Item -ItemType Directory -Path $portable -Force | Out-Null
$sums = @(Get-Content -LiteralPath (Join-Path $release 'SHA256SUMS.txt'))
if ($sums.Count -ne 2) { throw 'Expected exactly two release checksums.' }
foreach ($name in 'KAASHIFY-AirControl-Setup.exe','KAASHIFY-AirControl-Portable.zip') {
    $hash = (Get-FileHash -LiteralPath (Join-Path $release $name)).Hash
    if ($sums -notcontains "$hash  $name") {
        throw "Release checksum mismatch for $name."
    }
}

$setup = Join-Path $release 'KAASHIFY-AirControl-Setup.exe'
& "$PSScriptRoot/check_binary.ps1" -Path $setup -RequireSigned:$RequireSigned
tar.exe -xf (Join-Path $release 'KAASHIFY-AirControl-Portable.zip') -C $portable
$snapshotOptions = ''
if ($Screenshots) {
    $screens = Join-Path $root 'docs/screenshots'
    $snapshotOptions = "--capture-ui `"$screens`""
}
Test-App (Join-Path $portable 'KAASHIFY-AirControl') 'portable' $snapshotOptions
Write-Output 'Portable ZIP extracted, checksums passed, and the executable ran.'
if ($PortableOnly) { return }

$uninstaller = Join-Path $install 'unins000.exe'
try {
    $log = Join-Path $work 'setup.log'
    Invoke-AndCheck $setup "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR=`"$install`" /TASKS=desktopicon /LOG=`"$log`""
    foreach ($required in @($uninstaller, $registry, $startMenu, $desktop)) {
        if (-not (Test-Path -LiteralPath $required)) { throw "Installer did not produce $required." }
    }
    Test-Shortcuts $install
    Test-App $install 'installed'
    Write-Output 'Per-user install, Start Menu shortcut, desktop shortcut, and installed app passed.'
}
finally {
    if (Test-Path -LiteralPath $uninstaller) {
        Invoke-AndCheck $uninstaller '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART'
    }
}
foreach ($removed in @((Join-Path $install $exe), (Join-Path $install 'KAASHIFY-AirControl.ico'), $registry, $startMenu, $desktop)) {
    if (Test-Path -LiteralPath $removed) { throw "Uninstaller did not remove $removed." }
}
Write-Output 'Uninstall removed the application executable, installed-app entry, and shortcuts.'
