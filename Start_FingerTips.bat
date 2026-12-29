@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" "gesture_control.py"
) else (
    start "" pythonw "gesture_control.py"
)
