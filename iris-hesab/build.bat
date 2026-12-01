@echo off
chcp 65001 >nul
REM ===== ساخت نسخه نهایی آیریس حساب (کامپایل به کد ماشین با Nuitka) =====
REM پیش‌نیاز: Python 3.11 یا 3.12 (64 بیت) + Visual Studio Build Tools (C++)  +  Inno Setup 6
cd /d %~dp0
set PYTHONPATH=%~dp0app

python -m pip install -r requirements.txt || goto :err

if not exist license_manager\developer_private.key (
    echo [1] ساخت کلیدهای امنیتی (فقط بار اول)...
    python license_manager\license_manager.py init || goto :err
)

echo [2] کامپایل برنامه اصلی...
python -m nuitka --standalone --enable-plugin=pyside6 ^
  --windows-console-mode=disable ^
  --include-data-dir=app\fonts=fonts ^
  --nofollow-import-to=tkinter,unittest,pydoc,PySide6.QtWebEngineCore,PySide6.Qt3DCore ^
  --company-name="Hesaban Iris" --product-name="Iris Hesab" --file-version=1.0.0.0 --product-version=1.0.0.0 ^
  --output-dir=dist --output-filename=IrisHesab.exe ^
  --remove-output --assume-yes-for-downloads ^
  app\main.py || goto :err

echo [3] کامپایل پنل مدیریت لایسنس (فقط برای خودتان)...
python -m nuitka --onefile --enable-plugin=pyside6 --windows-console-mode=disable ^
  --include-module=security --include-module=pubkey --include-module=appsecret ^
  --output-dir=dist_license --output-filename=IrisLicenseManager.exe --remove-output --assume-yes-for-downloads ^
  license_manager\license_manager.py || goto :err

copy /y license_manager\developer_private.key dist_license\ >nul

echo [4] ساخت فایل نصب...
"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" setup.iss || goto :err

echo.
echo ===== تمام شد =====
echo فایل نصب مشتری:   Output\IrisHesab_Setup.exe
echo پنل لایسنس شما:   dist_license\IrisLicenseManager.exe  (+ فایل developer_private.key کنار آن)
pause
exit /b 0
:err
echo خطا در ساخت!
pause
exit /b 1
