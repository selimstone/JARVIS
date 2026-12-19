@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
set "PROJECT=C:\Projeler\JARVIS"
title JARVIS - EXE Olusturucu

echo ============================================
echo       JARVIS Windows EXE Olusturucu
echo ============================================
if not exist "%PROJECT%\" (
    echo HATA: Proje klasoru bulunamadi: %PROJECT%
    goto :fail
)
cd /d "%PROJECT%" || goto :fail

if not exist "app.py" (echo HATA: app.py bulunamadi.& goto :fail)
if not exist "jarvis.ico" (echo HATA: jarvis.ico bulunamadi.& goto :fail)
if not exist "model\" (echo HATA: model klasoru bulunamadi.& goto :fail)
if not exist ".env" (echo HATA: .env bulunamadi.& goto :fail)

set "PYTHON="
if exist ".venv\Scripts\python.exe" set "PYTHON=%CD%\.venv\Scripts\python.exe"
if not defined PYTHON if exist "venv\Scripts\python.exe" set "PYTHON=%CD%\venv\Scripts\python.exe"
if not defined PYTHON if exist "env\Scripts\python.exe" set "PYTHON=%CD%\env\Scripts\python.exe"
if not defined PYTHON (
    echo HATA: .venv, venv veya env altinda Python sanal ortami bulunamadi.
    echo Mevcut sanal ortaminizin adini kontrol edin.
    goto :fail
)

echo [1/5] Sanal ortam ve kutuphaneler kontrol ediliyor...
"%PYTHON%" -c "import sys; assert sys.version_info[:2] == (3,11), 'Python 3.11 gerekli'; import customtkinter, sounddevice, pyttsx3, requests, dotenv, vosk" 
if errorlevel 1 (echo HATA: Python surumu veya gerekli kutuphaneler hatali.& goto :fail)

"%PYTHON%" -m PyInstaller --version >nul 2>&1
if errorlevel 1 (
    echo [2/5] PyInstaller kuruluyor...
    "%PYTHON%" -m pip install pyinstaller
    if errorlevel 1 (echo HATA: PyInstaller kurulamadi.& goto :fail)
) else (
    echo [2/5] PyInstaller mevcut.
)

echo [3/5] EXE paketleniyor. Vosk model klasoru dahil ediliyor...
"%PYTHON%" -m PyInstaller --noconfirm --clean --onedir --windowed --name "JARVIS" --icon "jarvis.ico" --add-data "model;model" --add-data "jarvis.ico;." --collect-all vosk --collect-data customtkinter --hidden-import PIL._tkinter_finder --hidden-import pyttsx3.drivers.sapi5 "app.py"
if errorlevel 1 (echo HATA: PyInstaller derlemesi basarisiz.& goto :fail)
if not exist "dist\JARVIS\JARVIS.exe" (echo HATA: dist\JARVIS\JARVIS.exe olusturulamadi.& goto :fail)

 echo [4/5] .env EXE yanina kopyalaniyor...
copy /Y ".env" "dist\JARVIS\.env" >nul
if errorlevel 1 (echo HATA: .env kopyalanamadi.& goto :fail)

 echo [5/5] Masaustu kisayolu olusturuluyor...
set "JARVIS_EXE=%CD%\dist\JARVIS\JARVIS.exe"
set "JARVIS_ICON=%CD%\jarvis.ico"
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $desk=[Environment]::GetFolderPath('Desktop'); $shell=New-Object -ComObject WScript.Shell; $link=$shell.CreateShortcut((Join-Path $desk 'JARVIS.lnk')); $link.TargetPath=$env:JARVIS_EXE; $link.WorkingDirectory=[IO.Path]::GetDirectoryName($env:JARVIS_EXE); $link.IconLocation=$env:JARVIS_EXE+',0'; $link.Description='JARVIS Personal AI'; $link.Save()"
if errorlevel 1 (echo HATA: Masaustu kisayolu olusturulamadi.& goto :fail)

echo.
echo BASARILI: %JARVIS_EXE%
echo Tum dist\JARVIS klasorunu birlikte tasiyin.
pause
exit /b 0

:fail
echo.
echo ISLEM BASARISIZ. Hata mesajlarini yukaridan kontrol edin.
pause
exit /b 1
