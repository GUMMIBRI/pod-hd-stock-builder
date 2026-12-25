@echo off
cd /d "%~dp0"
where.exe pythonw.exe >nul 2>&1
if errorlevel 1 (
    echo This app requires Python 3 with Tkinter and pythonw.exe on PATH.
    pause
    exit /b 1
)
start "" pythonw.exe -B "%~dp0HD Builder.pyw"
