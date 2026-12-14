@echo off
setlocal
cd /d "%~dp0"
title JurnalKu Lokal - Port 8081

if not exist ".venv\Scripts\python.exe" (
    echo Virtual environment (.venv) belum ada. Menjalankan setup otomatis...
    call "%~dp0setup_windows.bat" --nopause
    if errorlevel 1 (
        echo [ERROR] Setup gagal. Silakan periksa instalasi Python Anda.
        pause
        exit /b 1
    )
)

echo ========================================================
echo   JurnalKu Lokal - Penulisan Artikel Jurnal (Port 8081)
echo ========================================================
echo Server berjalan di: http://127.0.0.1:8081
echo Tekan Ctrl+C untuk menghentikan server.
echo.

start "" /b cmd /c "timeout /t 2 /nobreak >nul && start http://127.0.0.1:8081"
".venv\Scripts\python.exe" -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8081
pause
