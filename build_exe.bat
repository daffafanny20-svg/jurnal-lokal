@echo off
setlocal
cd /d "%~dp0"
title Build EXE & Installer - JurnalKu Lokal

set "PY_EXE="
if exist ".venv\Scripts\python.exe" (
    set "PY_EXE=.venv\Scripts\python.exe"
) else if exist "D:\app-skripsi\.venv\Scripts\python.exe" (
    set "PY_EXE=D:\app-skripsi\.venv\Scripts\python.exe"
) else (
    where python >nul 2>&1
    if not errorlevel 1 set "PY_EXE=python"
)

if "%PY_EXE%"=="" (
    echo [ERROR] Python tidak ditemukan! Jalankan setup_windows.bat terlebih dahulu.
    pause
    exit /b 1
)

echo Menggunakan Python: %PY_EXE%
"%PY_EXE%" -m PyInstaller --version >nul 2>&1
if errorlevel 1 (
    echo Menginstal PyInstaller...
    "%PY_EXE%" -m pip install pyinstaller
    if errorlevel 1 (
        echo [ERROR] Gagal menginstal PyInstaller.
        pause
        exit /b 1
    )
)
"%PY_EXE%" -c "import webview" >nul 2>&1
if errorlevel 1 (
    echo Menginstal pywebview untuk jendela aplikasi desktop...
    "%PY_EXE%" -m pip install pywebview
    if errorlevel 1 (
        echo [ERROR] Gagal menginstal pywebview.
        pause
        exit /b 1
    )
)

echo.
echo [1/2] Membangun dist\JurnalKuLokal\JurnalKuLokal.exe ...
"%PY_EXE%" -m PyInstaller --noconfirm --clean JurnalKuLokal.spec
if errorlevel 1 (
    echo [ERROR] Build PyInstaller gagal.
    pause
    exit /b 1
)

echo.
echo [2/2] Mencari Inno Setup (ISCC.exe) untuk membuat Setup_JurnalKuLokal_v1.0.exe ...
set "ISCC_EXE="
if exist "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" set "ISCC_EXE=C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
if exist "C:\Program Files\Inno Setup 6\ISCC.exe" set "ISCC_EXE=C:\Program Files\Inno Setup 6\ISCC.exe"
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC_EXE=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if exist "C:\Program Files (x86)\Inno Setup 7\ISCC.exe" set "ISCC_EXE=C:\Program Files (x86)\Inno Setup 7\ISCC.exe"
if exist "C:\Program Files\Inno Setup 7\ISCC.exe" set "ISCC_EXE=C:\Program Files\Inno Setup 7\ISCC.exe"
if exist "%LOCALAPPDATA%\Programs\Inno Setup 7\ISCC.exe" set "ISCC_EXE=%LOCALAPPDATA%\Programs\Inno Setup 7\ISCC.exe"

if "%ISCC_EXE%"=="" (
    echo [INFO] Inno Setup 6 belum terinstal.
    echo Hasil EXE portable sudah siap di: dist\JurnalKuLokal\JurnalKuLokal.exe
    echo Untuk membuat installer 1-file, instal Inno Setup 6 dari https://jrsoftware.org/isinfo.php
    echo lalu buka dan compile file installer.iss (Ctrl+F9).
    pause
    exit /b 0
)

"%ISCC_EXE%" installer.iss
if errorlevel 1 (
    echo [ERROR] Compile Inno Setup gagal.
    pause
    exit /b 1
)

echo.
echo SELESAI! File installer siap dibagikan di:
echo   output_installer\Setup_JurnalKuLokal_v1.0.exe
pause
