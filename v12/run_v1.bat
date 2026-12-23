@echo off
cd /d "%~dp0"
py -3.13 -m pip install -r requirements.txt
if errorlevel 1 goto end
py -3.13 server.py --open
:end
pause
