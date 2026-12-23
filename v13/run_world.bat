@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
set OPENBLAS_NUM_THREADS=1
set OMP_NUM_THREADS=1
py -3.13 research13.py
if errorlevel 1 echo Research failed. The previous saved report is not a new result.
pause
