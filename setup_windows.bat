@echo off
setlocal
cd /d "%~dp0"
title Setup Virtual Environment JurnalKu Lokal

echo ========================================================
echo   Setup Environment Lokal - JurnalKu Lokal
echo ========================================================

where python >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python tidak ditemukan di PATH!
    echo Silakan instal Python 3.10+ terlebih dahulu dan centang "Add Python to PATH".
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo Membuat virtual environment lokal (.venv)...
    python -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Gagal membuat .venv. Pastikan modul venv tersedia.
        pause
        exit /b 1
    )
)

echo Menginstal dependensi Python dari requirements.txt...
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 (
    echo [ERROR] Gagal memperbarui pip.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Gagal menginstal dependensi dari requirements.txt.
    pause
    exit /b 1
)

echo.
echo Setup selesai! Siap menjalankan JurnalKu Lokal.
if /i not "%~1"=="--nopause" pause
