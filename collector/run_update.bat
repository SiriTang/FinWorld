@echo off
cd /d "%~dp0"
python -m pip install akshare pandas
if errorlevel 1 goto done
python collect_etf.py --start 20261216
:done
pause
