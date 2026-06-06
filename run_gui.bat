@echo off
title YiT - Video Localization Dashboard
echo =======================================================
echo          STARTING VIDEO LOCALIZATION DASHBOARD
echo =======================================================
echo.

:: Change directory to the folder where this batch file lives
cd /d "%~dp0"

:: -------------------------------------------------------
:: Suppress Streamlit's email onboarding prompt entirely.
:: The env-var approach is more reliable than config.toml
:: because it is set BEFORE the process starts.
:: -------------------------------------------------------
set STREAMLIT_BROWSER_GATHER_USAGE_STATS=false
set STREAMLIT_SERVER_HEADLESS=true
set PYTHONUNBUFFERED=1

:: Check venv
if not exist ".venv\Scripts\activate.bat" goto NO_VENV

echo [1/2] Activating virtual environment...
call .venv\Scripts\activate.bat

echo [2/2] Starting Streamlit dashboard...
echo       >> Access at: http://localhost:8501
echo.

streamlit run app.py ^
    --server.headless=true ^
    --browser.gatherUsageStats=false ^
    --server.port=8501

if %ERRORLEVEL% neq 0 (
    echo.
    echo [-] Streamlit crashed or failed to start.
    pause
)
goto END

:NO_VENV
echo [-] Error: Virtual environment (.venv) not found.
echo     Run:  python -m venv .venv
echo           .venv\Scripts\pip install -r requirements.txt
pause
exit /b 1

:END
