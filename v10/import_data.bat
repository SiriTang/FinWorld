@echo off
cd /d "%~dp0"
py -3.13 -m pip install -r requirements.txt
if errorlevel 1 goto end
py -3.13 store.py import "FinWorld_UPLOAD_quick_20160101_20261215.zip" "FinWorld_SUPPLEMENT_20261216_144102.zip" "FinWorld_ETF_UPLOAD_20160101_20261215_20261216_160719.zip"
:end
pause
