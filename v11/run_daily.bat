@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
py -3.13 daily11.py --collect
exit /b %errorlevel%
