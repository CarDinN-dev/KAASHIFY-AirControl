#define Title "KAASHIFY AirControl"
#define Version "1.2.2"
#define Main "KAASHIFY-AirControl.exe"
#define BrandIcon "KAASHIFY-AirControl.ico"
#ifndef Distribution
  #define Distribution "..\dist\KAASHIFY-AirControl"
#endif

[Setup]
AppId={{9EBA4949-860A-4F5B-8CDF-D4500D81C7A4}
AppName={#Title}
AppVersion={#Version}
AppPublisher=KAASHIFY
AppCopyright=© 2026 KAASHIFY
VersionInfoVersion={#Version}.0
VersionInfoTextVersion={#Version}
VersionInfoCompany=KAASHIFY
VersionInfoDescription={#Title} Setup
VersionInfoProductName={#Title}
VersionInfoProductVersion={#Version}.0
VersionInfoProductTextVersion={#Version}
VersionInfoCopyright=© 2026 KAASHIFY
DefaultDirName={localappdata}\Programs\KAASHIFY\AirControl
DefaultGroupName={#Title}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.22000
OutputDir=..\release
OutputBaseFilename=KAASHIFY-AirControl-Setup
SetupIconFile=..\aircontrol\assets\icon.ico
WizardSmallImageFile=..\aircontrol\assets\icon.png
WizardImageFile=..\build\wizard.png
UninstallDisplayIcon={app}\{#BrandIcon}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Tasks]
Name: desktopicon; Description: "Create a desktop shortcut"; Flags: unchecked

[Files]
Source: "{#Distribution}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
; Give the shell a fresh icon path when upgrading from the original executable icon.
Source: "..\aircontrol\assets\icon.ico"; DestDir: "{app}"; DestName: "{#BrandIcon}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#Title}"; Filename: "{app}\{#Main}"; IconFilename: "{app}\{#BrandIcon}"; IconIndex: 0; AppUserModelID: "KAASHIFY.AirControl"
Name: "{autodesktop}\{#Title}"; Filename: "{app}\{#Main}"; IconFilename: "{app}\{#BrandIcon}"; IconIndex: 0; AppUserModelID: "KAASHIFY.AirControl"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "KAASHIFY AirControl"; Flags: uninsdeletevalue

[Run]
Filename: "{app}\{#Main}"; Description: "Launch {#Title}"; Flags: nowait postinstall skipifsilent unchecked
