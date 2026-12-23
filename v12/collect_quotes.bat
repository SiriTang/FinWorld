@echo off
cd /d "%~dp0"
py -3.13 -m pip install -r collector\requirements.txt
if errorlevel 1 goto end
py -3.13 sync_local.py --quotes-only
:end
pause
