@echo off
cd /d "%~dp0"
py -3.13 -m pip install -r requirements.txt -r collector\requirements.txt
if errorlevel 1 exit /b 1
echo Ready. Optional paper engine: install baseline_v06 dependencies separately.
pause
