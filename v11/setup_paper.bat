@echo off
cd /d "%~dp0"
py -3.13 -m pip install -r requirements.txt "numpy>=1.26,<3" "scipy>=1.11,<2" "scikit-learn>=1.3,<2" "joblib>=1.3,<2" torch
pause
