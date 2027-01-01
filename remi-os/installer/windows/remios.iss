; Remi OS - Inno Setup 6 skripta (Windows instalater, jedan klik).
; Build: build.ps1 u ovom direktorijumu (PyInstaller + Inno Setup).

#define MyAppName "Remi OS"
#define MyAppVersion "0.1.2"
#define MyAppPublisher "Remi"
#define MyAppExeName "RemiOS.exe"
; Stabilan AppId (ne menjati izmedju verzija!)
#define MyAppId "{{8E3F2C6A-5B7D-4F1E-9A3C-2D4B6E8F0A1B}"

[Setup]
AppId={#MyAppId}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\RemiOS
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
; Admin je potreban zbog firewall pravila (netsh); aplikacija se i dalje instalira u %LOCALAPPDATA%\Programs\RemiOS.
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\..\dist-installer
OutputBaseFilename=RemiOS-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayName={#MyAppName} {#MyAppVersion}
; SetupIconFile=..\..\assets\remi.ico   ; dodati kada ikona postoji

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Napravi precicu na radnoj povrsini"; GroupDescription: "Dodatne opcije:"; Flags: unchecked
Name: "autostart"; Description: "Pokreni Remi OS automatski pri prijavi na Windows"; GroupDescription: "Dodatne opcije:"; Flags: checkedonce

[Files]
Source: "..\..\dist\RemiOS\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon
Name: "{userstartup}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: autostart

[Run]
; Dozvoli robotu (LAN) da se poveze na TCP 8770. Wizard/panel ostaju samo loopback
; (server ih odbija sa LAN-a), WS i /v1 traze token; /health je bezopasan.
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""Remi OS (robot)"" dir=in action=allow protocol=TCP localport=8770 profile=any"; Flags: runhidden waituntilterminated
Filename: "{app}\{#MyAppExeName}"; Description: "Pokreni {#MyAppName} sada"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""Remi OS (robot)"""; Flags: runhidden waituntilterminated; RunOnceId: "RemiOsFirewallRule"

[UninstallDelete]
; Brisemo samo logove u instalacionom direktorijumu; podaci roditelja
; (%LOCALAPPDATA%\RemiOS: modeli, memorija, razgovori) se NE brisu.
Type: filesandordirs; Name: "{app}\logs"
