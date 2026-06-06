@echo off
title Export Douyin Cookies (Admin Required)
echo =======================================================
echo    DOUYIN COOKIE EXPORTER  -  Run as Administrator
echo =======================================================
echo.
cd /d "%~dp0"

:: Check if we are running as admin
net session >nul 2>&1
if %ERRORLEVEL% neq 0 (
    echo [!] NOT running as Administrator!
    echo.
    echo     Chrome v130+ uses App-Bound Encryption.
    echo     This script MUST be run as Administrator to decrypt cookies.
    echo.
    echo     Right-click this file and choose "Run as administrator"
    echo.
    pause
    exit /b 1
)

echo [OK] Running as Administrator.
echo.
echo [*] Extracting Douyin cookies from Chrome/Edge...
echo.

if not exist ".venv\Scripts\activate.bat" (
    echo [-] Virtual environment not found. Run setup first.
    pause
    exit /b 1
)

call .venv\Scripts\activate.bat
python export_cookies.py

echo.
if exist "cookies.txt" (
    echo [SUCCESS] cookies.txt is ready. You can now close this window
    echo           and use the dashboard to download Douyin videos.
) else (
    echo [FAILED] cookies.txt was not created. See error above.
    echo.
    echo ALTERNATIVE: Export manually from Chrome extension:
    echo   1. Install: Get cookies.txt LOCALLY (Chrome Web Store)
    echo   2. Open https://www.douyin.com in Chrome
    echo   3. Click extension icon ^> Export
    echo   4. Save the file here: %~dp0cookies.txt
)

echo.
pause
