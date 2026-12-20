@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
set "PROJECT=C:\Projeler\JARVIS"
title JARVIS - EXE ve Guncelleme Sistemi

if not exist "%PROJECT%\" (echo HATA: Proje klasoru bulunamadi.& goto :fail)
cd /d "%PROJECT%" || goto :fail
for %%F in (app.py updater.py create_release_zip.py jarvis.ico .env) do if not exist "%%F" (echo HATA: %%F bulunamadi.& goto :fail)
if not exist "model\" (echo HATA: model klasoru bulunamadi.& goto :fail)

set "PYTHON="
if exist ".venv\Scripts\python.exe" set "PYTHON=%CD%\.venv\Scripts\python.exe"
if not defined PYTHON if exist "venv\Scripts\python.exe" set "PYTHON=%CD%\venv\Scripts\python.exe"
if not defined PYTHON if exist "env\Scripts\python.exe" set "PYTHON=%CD%\env\Scripts\python.exe"
if not defined PYTHON (echo HATA: Python sanal ortami bulunamadi.& goto :fail)

"%PYTHON%" -c "import sys; assert sys.version_info[:2] == (3,11); import customtkinter, sounddevice, pyttsx3, requests, dotenv, vosk"
if errorlevel 1 (echo HATA: Python veya kutuphaneler kontrol edilemedi.& goto :fail)
"%PYTHON%" -m PyInstaller --version >nul 2>&1
if errorlevel 1 "%PYTHON%" -m pip install pyinstaller
if errorlevel 1 goto :fail

 echo [1/5] JARVIS uygulamasi paketleniyor...
"%PYTHON%" -m PyInstaller --noconfirm --clean --onedir --windowed --name "JARVIS" --icon "jarvis.ico" --add-data "model;model" --add-data "jarvis.ico;." --collect-all vosk --collect-data customtkinter --hidden-import PIL._tkinter_finder --hidden-import pyttsx3.drivers.sapi5 "app.py"
if errorlevel 1 goto :fail

 echo [2/5] Guncelleyici EXE olusturuluyor...
"%PYTHON%" -m PyInstaller --noconfirm --clean --onefile --windowed --name "JARVIS-Updater" "updater.py"
if errorlevel 1 goto :fail

 echo [3/5] Sabit kurulum klasorune kopyalaniyor...
set "INSTALL=%LOCALAPPDATA%\Programs\JARVIS"
set "UPDATER_DIR=%LOCALAPPDATA%\Programs\JARVIS-Updater"
set "DIST=%CD%\dist\JARVIS"
if not exist "%INSTALL%" mkdir "%INSTALL%"
robocopy "%DIST%" "%INSTALL%" /E /XF .env /XD "%DIST%\_internal\model" >nul
if errorlevel 8 (echo HATA: JARVIS dosyalari kopyalanamadi.& goto :fail)
if not exist "%INSTALL%\.env" copy /Y ".env" "%INSTALL%\.env" >nul
if not exist "%INSTALL%\_internal\model\" robocopy "dist\JARVIS\_internal\model" "%INSTALL%\_internal\model" /E >nul
if errorlevel 8 (echo HATA: Vosk modeli kopyalanamadi.& goto :fail)
if not exist "%UPDATER_DIR%" mkdir "%UPDATER_DIR%"
copy /Y "dist\JARVIS-Updater.exe" "%UPDATER_DIR%\JARVIS-Updater.exe" >nul
if errorlevel 1 goto :fail

 echo [4/5] Masaustu kisayolu olusturuluyor...
set "JARVIS_EXE=%INSTALL%\JARVIS.exe"
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $desk=[Environment]::GetFolderPath('Desktop'); $shell=New-Object -ComObject WScript.Shell; $link=$shell.CreateShortcut((Join-Path $desk 'JARVIS.lnk')); $link.TargetPath=$env:JARVIS_EXE; $link.WorkingDirectory=[IO.Path]::GetDirectoryName($env:JARVIS_EXE); $link.IconLocation=$env:JARVIS_EXE+',0'; $link.Description='JARVIS Personal AI'; $link.Save()"
if errorlevel 1 goto :fail

 echo [5/5] GitHub Release paketi hazirlaniyor...
"%PYTHON%" create_release_zip.py
if errorlevel 1 goto :fail

echo.
echo BASARILI: %INSTALL%\JARVIS.exe
echo Guncelleyici: %UPDATER_DIR%\JARVIS-Updater.exe
echo Release paketi: %CD%\dist\JARVIS-update.zip
echo Masaustu kisayolu artik sabit kurulum klasorunu kullaniyor.
pause
exit /b 0

:fail
echo.
echo ISLEM BASARISIZ. Hata mesajlarini kontrol edin.
pause
exit /b 1
