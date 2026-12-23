@echo off
cd /d "%~dp0"
py -3.13 -m pip install -r requirements.txt -r collector\requirements.txt -r requirements_research.txt
pause
