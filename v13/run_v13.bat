@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
py -3.13 server.py --open
if errorlevel 1 echo FinWorld server stopped. Send this console output if there is an error.
pause
