@echo off
cd /d "%~dp0"
set "PYTHONDONTWRITEBYTECODE=1"
set "PYTHON_CMD=python"
if exist "..\..\full_project\.venv\Scripts\python.exe" set "PYTHON_CMD=..\..\full_project\.venv\Scripts\python.exe"
echo Building the feature table...
"%PYTHON_CMD%" "trained_model\scripts\build_feature_table.py"
if errorlevel 1 goto failed
echo Training and exporting the TinyML model...
"%PYTHON_CMD%" "trained_model\scripts\train_tiny_mlp.py"
if errorlevel 1 goto failed
echo Training completed successfully.
pause
exit /b 0
:failed
echo Training failed. Read the error shown above.
pause
exit /b 1

