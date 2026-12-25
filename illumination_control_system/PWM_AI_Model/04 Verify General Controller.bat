@echo off
cd /d "%~dp0"
set "PYTHONDONTWRITEBYTECODE=1"
set "PYTHON_CMD=python"
if exist "..\..\full_project\.venv\Scripts\python.exe" set "PYTHON_CMD=..\..\full_project\.venv\Scripts\python.exe"
"%PYTHON_CMD%" "verify_pwm_controller.py"
pause

