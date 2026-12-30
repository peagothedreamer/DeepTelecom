@echo off
setlocal
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
    echo Please set up the DeepTelecom Python 3.12 environment first. See README.md
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m studio.launch %*
if errorlevel 1 (
    echo DeepTelecom Studio could not start. See the message above and README.md
    pause
    exit /b 1
)
