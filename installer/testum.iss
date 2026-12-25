#define MyAppName "Testum"
#ifndef MyAppVersion
  #define MyAppVersion "0.0.0"
#endif
#define MyAppPublisher "Testum"
#define MyAppURL "https://github.com/georgiirosinskyi/testum"
#define MyAppExeName "testum.exe"
; Held by a running server, see hold_running_mutex() in testum/binary_entry.py
#define MyAppMutex "TestumServerRunning"

[Setup]
; The id of WebQuiz, the former name: the installer updates an installed WebQuiz in its folder
AppId={{B8F3D2A1-7C4E-4F9B-A1D6-3E8C5F2B9D4A}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}/issues
AppUpdatesURL={#MyAppURL}/releases
VersionInfoVersion={#MyAppVersion}
SetupIconFile=..\assets\icon.ico
UninstallDisplayName={#MyAppName}
UninstallDisplayIcon={app}\{#MyAppExeName}
; Setup and uninstall ask to close a running server first: it may be in the middle of a quiz
AppMutex={#MyAppMutex}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
UsePreviousGroup=no
AllowNoIcons=yes
OutputDir=.
OutputBaseFilename=testum-windows-setup
Compression=lzma
SolidCompression=yes
WizardStyle=modern
; The binary is 64-bit; Windows 10 is the oldest supported version
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
; The language of Windows, also for an update of an installation made in English;
; the dialog appears only when Windows has a language that is not in the list
UsePreviousLanguage=no
ShowLanguageDialog=auto

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "ukrainian"; MessagesFile: "compiler:Languages\Ukrainian.isl"

[CustomMessages]
english.DataLeft=Your quizzes, results and settings are still in the folder:%n%1%n%nDelete it yourself if you no longer need them.
ukrainian.DataLeft=Ваші тести, результати й налаштування лишилися в теці:%n%1%n%nВидаліть її самі, якщо вони більше не потрібні.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

; The server keeps its files next to the program. In Program Files (installation for all users)
; it needs the permission; a folder of one user must not be open to the others
[Dirs]
Name: "{app}"; Permissions: users-modify; Check: IsAdminInstallMode

; Files of WebQuiz, the former name. Its webquiz.yaml stays, the server still reads it
[InstallDelete]
Type: files; Name: "{app}\webquiz.exe"
Type: files; Name: "{autoprograms}\WebQuiz\WebQuiz.lnk"
Type: files; Name: "{autoprograms}\WebQuiz\Uninstall WebQuiz.lnk"
Type: dirifempty; Name: "{autoprograms}\WebQuiz"
; The shortcut had an English name in every language
Type: files; Name: "{group}\Uninstall {#MyAppName}.lnk"

[Files]
Source: "{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent

[Code]
{ The uninstaller removes only the files it installed: say where the user's files are }
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if (CurUninstallStep = usPostUninstall) and not UninstallSilent and
     DirExists(ExpandConstant('{app}\archive')) then
    MsgBox(FmtMessage(CustomMessage('DataLeft'), [ExpandConstant('{app}')]), mbInformation, MB_OK);
end;
