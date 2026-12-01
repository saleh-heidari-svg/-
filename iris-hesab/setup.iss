; Inno Setup — فایل نصب آیریس حساب (با میانبر روی دسکتاپ)
[Setup]
AppId={{8F3C2A71-5B9E-4D0C-9A6E-1A2B3C4D5E6F}
AppName=آیریس حساب
AppVersion=1.0.0
AppPublisher=توسعه فناوری هوشمند حسابان آیریس
DefaultDirName={autopf}\IrisHesab
DefaultGroupName=آیریس حساب
OutputBaseFilename=IrisHesab_Setup
Compression=lzma2/ultra64
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
WizardStyle=modern
DisableProgramGroupPage=yes

[Languages]
Name: "fa"; MessagesFile: "compiler:Languages\Persian.isl"

[Tasks]
Name: "desktopicon"; Description: "ساخت میانبر روی دسکتاپ"; Flags: checkedonce

[Files]
Source: "dist\main.dist\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\آیریس حساب"; Filename: "{app}\IrisHesab.exe"
Name: "{autodesktop}\آیریس حساب"; Filename: "{app}\IrisHesab.exe"; Tasks: desktopicon

[Dirs]
; پوشه اطلاعات (دیتابیس رمزنگاری‌شده، لایسنس و بک‌آپ‌ها)
Name: "{commonappdata}\IrisHesab"; Permissions: users-modify

[Run]
Filename: "{app}\IrisHesab.exe"; Description: "اجرای آیریس حساب"; Flags: nowait postinstall skipifsilent
