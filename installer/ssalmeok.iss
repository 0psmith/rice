; 쌀먹 설치 파일 (Inno Setup 6). 사용자 단위 설치(관리자 권한 없음), PyInstaller 폴더 방식(onedir) 결과를 묶습니다.
; 만들기:  1_build.bat setup   (onedir 빌드 -> ISCC /DAppVersion=<version.py 의 VERSION> -> dist\ssalmeok_setup.exe)
; 설계와 이유: docs/adr/0002-인스톨러.md
;
; - 설치 위치: %LOCALAPPDATA%\Programs\쌀먹 (바꿀 수 있음). 저장 파일(%APPDATA%\쌀먹)은 설치·업데이트·제거 어디서도 건드리지 않음
; - 설치판 표시: exe 옆의 installed.txt (앱의 updater.INSTALLED_MARKER). 앱은 이 파일로 설치판인지 알고 설치 파일로 업데이트함
; - 앱이 켜져 있으면 설치·제거하지 않음 (AppMutex = 앱의 뮤텍스 Local\ssalmeok, platform/single_instance.py)
; - 앱이 띄우는 업데이트:  ssalmeok_setup.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /oldpid=<앱 pid>
;   설치 파일은 그 pid 가 끝나기를 기다렸다가 설치하고, 끝나면 앱을 --after-update <pid> 로 다시 켬 (부스트 이어 주기, ADR 0001)
; - 자동 실행: HKCU\...\Run 의 값 ssalmeok (앱의 platform/autostart.py 와 같은 이름). 제거할 때 이 설치 폴더를 가리키면 지움

#ifndef AppVersion
  #error AppVersion 이 없어요. 1_build.bat setup 으로 만들거나 ISCC /DAppVersion=2.3 처럼 주세요.
#endif
#ifndef SourceDir
  #define SourceDir "..\dist\쌀먹_qt"
#endif
#ifndef OutputDir
  #define OutputDir "..\dist"
#endif

#define AppName "쌀먹"
#define AppExeName "쌀먹_qt.exe"
#define AppMutexName "Local\ssalmeok"
#define RunKey "Software\Microsoft\Windows\CurrentVersion\Run"
#define RunValueName "ssalmeok"
; 앱이 SetCurrentProcessExplicitAppUserModelID 로 쓰는 값(app.APP_USER_MODEL_ID)과 같아야 함.
; 바로가기에 없으면 Windows가 바로가기와 켜진 창을 다른 앱으로 보아 작업 표시줄에 아이콘이 둘 생김 (#111)
#define AppUserModelID "쌀먹.Qt"
#define RepoUrl "https://github.com/0psmith/rice"

[Setup]
; AppId 는 바꾸지 않음 (바꾸면 업데이트가 같은 설치로 인식되지 않고 제거 항목이 둘이 됨)
AppId={{A490B03D-F41A-40F8-BE35-B72E08042A2B}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} v{#AppVersion}
AppPublisher=0psmith
AppPublisherURL={#RepoUrl}
AppSupportURL={#RepoUrl}/issues
AppUpdatesURL={#RepoUrl}/releases
VersionInfoVersion={#AppVersion}
VersionInfoProductName={#AppName}
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\{#AppName}
DisableProgramGroupPage=yes
OutputDir={#OutputDir}
OutputBaseFilename=ssalmeok_setup
SetupIconFile=..\resources\icon.ico
UninstallDisplayIcon={app}\{#AppExeName}
UninstallDisplayName={#AppName}
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
ShowLanguageDialog=no
; 앱이 켜져 있으면 "끄고 다시 시도" 안내. 앱이 띄운 조용한 업데이트는 InitializeSetup 이 앱이 끝나기를 먼저 기다림
AppMutex={#AppMutexName}
; 재시작 관리자로 앱을 강제로 끄지 않음 (앱은 끝날 때 저장하므로 위 AppMutex 안내로 직접 끄게 함)
CloseApplications=no
RestartApplications=no

[Languages]
Name: "korean"; MessagesFile: "compiler:Languages\Korean.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "autostart"; Description: "윈도우 시작 시 자동 실행"; GroupDescription: "시작:"; Flags: unchecked

[InstallDelete]
; 버전마다 묶인 파일 목록이 달라질 수 있어 지난 버전의 라이브러리 폴더를 지우고 새로 넣음
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "installed.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExeName}"; AppUserModelID: "{#AppUserModelID}"
; 앱이 띄운 업데이트에서는 다시 만들지 않음 (사용자가 지운 바로가기가 되살아나지 않게)
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; AppUserModelID: "{#AppUserModelID}"; Tasks: desktopicon; Check: not IsAppUpdate

[Registry]
; 설치할 때 고른 경우에만 씀. 앱이 띄운 업데이트에서는 쓰지 않음 (설치 뒤 설정 창에서 끈 것을 되돌리지 않게)
Root: HKCU; Subkey: "{#RunKey}"; ValueType: string; ValueName: "{#RunValueName}"; ValueData: """{app}\{#AppExeName}"""; Tasks: autostart; Check: not IsAppUpdate

[Run]
Filename: "{app}\{#AppExeName}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
; 앱이 띄운 업데이트: 끝나면 다시 켬. 새 앱은 이전 pid 로 부스트를 이어 받음
Filename: "{app}\{#AppExeName}"; Parameters: "--after-update {code:OldPid}"; Flags: nowait; Check: IsAppUpdate

[UninstallDelete]
; 앱이 만든 것은 없지만, 혹시 남은 받다 만 파일과 라이브러리 폴더를 지움 ({app} 은 비면 같이 지워짐. 폴더째 지우지 않음:
; 사용자가 다른 파일이 있는 폴더에 설치했을 수도 있으므로)
Type: filesandordirs; Name: "{app}\_internal"
Type: files; Name: "{app}\*.old"
Type: files; Name: "{app}\*.new"

[Code]
const
  SYNCHRONIZE = $00100000;
  WAIT_APP_MS = 30000;          { 앱이 저장하고 끝나기를 기다리는 최대 시간 }
  WAIT_MUTEX_TRIES = 50;        { 그 뒤 뮤텍스가 풀리기를 200ms 씩 기다리는 횟수 }

function OpenProcess(dwDesiredAccess: Cardinal; bInheritHandle: BOOL; dwProcessId: Cardinal): THandle;
  external 'OpenProcess@kernel32.dll stdcall';
function WaitForSingleObject(hHandle: THandle; dwMilliseconds: Cardinal): Cardinal;
  external 'WaitForSingleObject@kernel32.dll stdcall';
function CloseHandle(hObject: THandle): BOOL;
  external 'CloseHandle@kernel32.dll stdcall';

{ /oldpid=<숫자> 로 받은 앱 pid (숫자가 아니면 빈 글자) }
function OldPid(Param: String): String;
var
  S: String;
  I: Integer;
begin
  Result := '';
  S := Trim(ExpandConstant('{param:oldpid|}'));
  if (S = '') or (Length(S) > 9) then
    Exit;
  for I := 1 to Length(S) do
    if (S[I] < '0') or (S[I] > '9') then
      Exit;
  if StrToIntDef(S, 0) > 0 then
    Result := S;
end;

{ 앱이 띄운 업데이트인지 (/oldpid 가 있음) }
function IsAppUpdate: Boolean;
begin
  Result := OldPid('') <> '';
end;

{ AppMutex 확인보다 먼저 불림: 앱이 띄운 업데이트면 앱이 끝나기를 기다림 (조용한 설치에서 "앱이 켜져 있음" 상자는 취소로 처리되므로) }
function InitializeSetup: Boolean;
var
  H: THandle;
  Tries: Integer;
begin
  Result := True;
  if not IsAppUpdate then
    Exit;
  Log('앱이 띄운 업데이트: pid ' + OldPid('') + ' 가 끝나기를 기다림');
  H := OpenProcess(SYNCHRONIZE, False, StrToInt(OldPid('')));
  if H <> 0 then
  begin
    WaitForSingleObject(H, WAIT_APP_MS);
    CloseHandle(H);
  end;
  Tries := 0;
  while CheckForMutexes('{#AppMutexName}') and (Tries < WAIT_MUTEX_TRIES) do
  begin
    Sleep(200);
    Tries := Tries + 1;
  end;
end;

{ 제거: 자동 실행 값이 이 설치 폴더의 exe 를 가리키면 지움 (다른 곳의 포터블 쌀먹을 가리키는 값은 그대로) }
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Value, Exe: String;
begin
  if CurUninstallStep <> usUninstall then
    Exit;
  if RegQueryStringValue(HKCU, '{#RunKey}', '{#RunValueName}', Value) then
  begin
    Exe := ExpandConstant('{app}\{#AppExeName}');
    if Pos(Lowercase(Exe), Lowercase(Value)) > 0 then
      RegDeleteValue(HKCU, '{#RunKey}', '{#RunValueName}');
  end;
end;
