; Inno Setup 6 script - one-file installer for FDMS InvoiceGuard
#define AppName "FDMS InvoiceGuard"
#ifndef AppVer
#define AppVer  "4.7"
#endif
[Setup]
AppId={{6C1F5D0E-5B0A-4E0B-9B52-FD35A1E0C0A4}
AppName={#AppName}
AppVersion={#AppVer}
AppPublisher=ZEROBUG INC
DefaultDirName={autopf}\FDMS_InvoiceGuard
DefaultGroupName={#AppName}
OutputDir=..\..\dist
OutputBaseFilename=FDMS_InvoiceGuard_Setup_{#AppVer}
SetupIconFile=..\..\app\assets\fdms.ico
UninstallDisplayIcon={app}\FDMS_InvoiceGuard.exe
Compression=lzma2
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
WizardStyle=modern
[Files]
Source: "..\..\dist\FDMS_InvoiceGuard\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\FDMS_InvoiceGuard.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\FDMS_InvoiceGuard.exe"; Tasks: desktopicon
[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked
[Run]
Filename: "{app}\FDMS_InvoiceGuard.exe"; Description: "Launch {#AppName}"; Flags: nowait postinstall skipifsilent
