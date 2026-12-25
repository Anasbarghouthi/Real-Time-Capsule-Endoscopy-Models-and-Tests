@echo off
cd /d "%~dp0"
set "PYTHONDONTWRITEBYTECODE=1"
set "PYTHON_CMD=python"
if exist "..\..\full_project\.venv\Scripts\python.exe" set "PYTHON_CMD=..\..\full_project\.venv\Scripts\python.exe"
"%PYTHON_CMD%" "trained_model\scripts\manual_test_gui.py"
if errorlevel 1 pause

