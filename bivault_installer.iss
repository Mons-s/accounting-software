; Bivault Installer Script — Inno Setup 6
; Run:  "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" bivault_installer.iss

#define AppName    "Bivault"
#define AppVersion "1.0.0"
#define AppPublisher "Bivault"
#define AppURL     "https://bivault.in"
#define AppExe     "Bivault.exe"
#define SrcDir     "dist\Bivault"

[Setup]
AppId={{B1VAULT-ACCT-2026-MONO-XXXXXXXXXX}}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppURL}
AppSupportURL={#AppURL}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
AllowNoIcons=yes
; Output
OutputDir=installer
OutputBaseFilename=BivaultSetup
SetupIconFile=app_icon.ico
Compression=lzma2/ultra64
SolidCompression=yes
CompressionThreads=auto
; UI
WizardStyle=modern
WizardSizePercent=120
DisableWelcomePage=no
; Misc
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64compatible
ChangesEnvironment=no
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
VersionInfoVersion={#AppVersion}
VersionInfoCompany={#AppPublisher}
VersionInfoDescription={#AppName} Installer

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "quicklaunchicon"; Description: "{cm:CreateQuickLaunchIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
; Bundle the entire PyInstaller output folder, excluding runtime-generated files
Source: "{#SrcDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs; Excludes: "config.json,.lic,accounting.db,Invoices,Backups,crash_report.log,crash_report.log.old"

[Icons]
Name: "{group}\{#AppName}";           Filename: "{app}\{#AppExe}"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}";     Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
; Offer to launch after install
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; \
  Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Clean up user data written to %LOCALAPPDATA%\Bivault\ at runtime
Type: files; Name: "{localappdata}\Bivault\config.json"
Type: files; Name: "{localappdata}\Bivault\.lic"
Type: files; Name: "{localappdata}\Bivault\accounting.db"
Type: filesandordirs; Name: "{localappdata}\Bivault\Invoices"
Type: filesandordirs; Name: "{localappdata}\Bivault\Backups"
Type: files; Name: "{localappdata}\Bivault\crash_report.log"
Type: files; Name: "{localappdata}\Bivault\crash_report.log.old"
Type: dirifempty; Name: "{localappdata}\Bivault"
