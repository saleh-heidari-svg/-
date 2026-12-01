@echo off
chcp 65001 >nul
REM ===== ساخت سریع exe آیریس حساب — فقط به Python 3.12 نیاز دارد =====
REM Python را از python.org نصب کنید و تیک "Add python.exe to PATH" را بزنید. بعد روی این فایل دوبار کلیک کنید.
cd /d %~dp0
set PYTHONPATH=%~dp0app

python -m pip install --upgrade pip
python -m pip install PySide6 jdatetime cryptography requests pyinstaller || goto :err

if not exist license_manager\developer_private.key (
    echo ساخت کلیدهای امنیتی (فقط بار اول)...
    python license_manager\license_manager.py init || goto :err
)

echo ساخت برنامه اصلی...
python -m PyInstaller --noconfirm --clean --windowed --name IrisHesab ^
  --paths app --add-data "app\fonts;fonts" ^
  --distpath dist_easy --workpath build_tmp app\main.py || goto :err

echo ساخت پنل مدیریت لایسنس...
python -m PyInstaller --noconfirm --onefile --windowed --name IrisLicenseManager ^
  --paths app --hidden-import security --hidden-import pubkey --hidden-import appsecret ^
  --distpath dist_easy --workpath build_tmp license_manager\license_manager.py || goto :err
copy /y license_manager\developer_private.key dist_easy\ >nul

echo ساخت میانبر روی دسکتاپ...
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\آیریس حساب.lnk');$s.TargetPath='%~dp0dist_easy\IrisHesab\IrisHesab.exe';$s.WorkingDirectory='%~dp0dist_easy\IrisHesab';$s.Save()"

echo.
echo ===== تمام شد =====
echo برنامه:        dist_easy\IrisHesab\IrisHesab.exe   (میانبر روی دسکتاپ ساخته شد)
echo پنل لایسنس:    dist_easy\IrisLicenseManager.exe   (فقط برای خودتان — به مشتری ندهید)
pause
exit /b 0
:err
echo خطا در ساخت!
pause
exit /b 1
