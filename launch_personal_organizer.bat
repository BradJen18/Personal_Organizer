@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" (
    start "Personal Organizer" ".venv\Scripts\pythonw.exe" "desktop_app.py"
) else (
    start "Personal Organizer" pythonw.exe "desktop_app.py"
)
