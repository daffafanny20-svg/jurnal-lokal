[Setup]
AppName=JurnalKu Lokal
AppVersion=1.0.0
AppPublisher=JurnalKu Lokal
DefaultDirName={localappdata}\JurnalKuLokal
DefaultGroupName=JurnalKu Lokal
OutputDir=output_installer
OutputBaseFilename=Setup_JurnalKuLokal_v1.0
SetupIconFile=frontend\favicon.ico
Compression=lzma2/max
SolidCompression=yes
PrivilegesRequired=lowest
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Buat ikon shortcut di Desktop"; GroupDescription: "Ikon Tambahan:"

[Files]
Source: "dist\JurnalKuLokal\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\JurnalKu Lokal"; Filename: "{app}\JurnalKuLokal.exe"
Name: "{group}\Uninstall JurnalKu Lokal"; Filename: "{uninstallexe}"
Name: "{autodesktop}\JurnalKu Lokal"; Filename: "{app}\JurnalKuLokal.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\JurnalKuLokal.exe"; Description: "Jalankan JurnalKu Lokal sekarang"; Flags: nowait postinstall skipifsilent
