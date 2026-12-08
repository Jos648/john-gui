@echo off
chcp 65001 >nul
title John the Ripper - Local GUI
cd /d "%~dp0"

echo ==========================================
echo   John the Ripper - Local GUI baslayir
echo ==========================================
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo [XETA] Python tapilmadi. Zehmet olmasa Python 3 qur: https://www.python.org/downloads/
    pause
    exit /b 1
)

if not exist venv (
    echo [1/3] Virtual environment yaradilir...
    python -m venv venv
)

echo [2/3] Kitabxanalar qurulur...
call venv\Scripts\activate.bat
pip install -q -r requirements.txt

echo [3/3] Server baslayir: http://127.0.0.1:5000
start "" http://127.0.0.1:5000
python app.py

pause
