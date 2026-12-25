@echo off
cd /d "%~dp0"
"..\..\..\full_project\.venv\Scripts\python.exe" "scripts\manual_test_gui.py"
if errorlevel 1 pause
