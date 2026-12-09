@echo off
REM Housing Policy Navigator - one-click start on Windows.
REM First run: creates a virtual environment in .venv and installs requirements (needs internet once).
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment...
    call :make_venv || goto :error
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :error
)

if not exist "warehouse\housing_navigator.duckdb" (
    echo Building the warehouse from the saved raw data...
    ".venv\Scripts\python.exe" run_pipeline.py || goto :error
)

echo Starting the dashboard at http://localhost:8501 ...
".venv\Scripts\python.exe" -m streamlit run app\streamlit_app.py %*
goto :eof

:make_venv
REM Use the Python launcher (py) when it exists - python.org installs it even if Python is not on PATH.
where py >nul 2>nul
if not errorlevel 1 (
    py -3 -m venv .venv
    exit /b
)
python -m venv .venv
exit /b

:error
echo.
echo Something went wrong. Make sure Python 3.10 or newer is installed (python.org) and try again.
pause
