#define MyAppName "Testum"
#ifndef MyAppVersion
  #define MyAppVersion "0.0.0"
#endif
#define MyAppPublisher "Testum"
#define MyAppURL "https://github.com/georgiirosinskyi/testum"
#define MyAppExeName "testum.exe"

[Setup]
; The id of WebQuiz, the former name: the installer updates an installed WebQuiz in its folder
AppId={{B8F3D2A1-7C4E-4F9B-A1D6-3E8C5F2B9D4A}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}/issues
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
UsePreviousGroup=no
AllowNoIcons=yes
OutputDir=.
OutputBaseFilename=testum-windows-setup
Compression=lzma
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Dirs]
Name: "{app}"; Permissions: users-modify

; Files of WebQuiz, the former name. Its webquiz.yaml stays, the server still reads it
[InstallDelete]
Type: files; Name: "{app}\webquiz.exe"
Type: files; Name: "{autoprograms}\WebQuiz\WebQuiz.lnk"
Type: files; Name: "{autoprograms}\WebQuiz\Uninstall WebQuiz.lnk"
Type: dirifempty; Name: "{autoprograms}\WebQuiz"

[Files]
Source: "{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
