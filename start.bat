@echo off
:: One-click launcher for the GPSC Underground Cable System app.
:: Double-click this file (or run it in CMD) to start the app.

cd /d "%~dp0"

echo === GPSC Underground Cable System ===

:: Create virtual environment if missing
if not exist ".venv\Scripts\streamlit.exe" (
    echo Setting up environment ^(first run — takes ~1 min^)...
    python -m venv .venv
    if errorlevel 1 (
        echo ERROR: Python not found. Install Python 3.12 from https://python.org
        pause
        exit /b 1
    )
    .venv\Scripts\python.exe -m pip install --upgrade pip -q
    .venv\Scripts\python.exe -m pip install -r code\requirements.txt -q
    echo Environment ready.
)

:: Copy .env template if not yet created
if not exist "code\.env" (
    copy code\.env.example code\.env >nul
    echo Created code\.env — fill in your DB credentials to use live data.
)

echo Starting app — opening http://localhost:8501 ...
start "" "http://localhost:8501"
.venv\Scripts\streamlit run code\UG.py

pause
