@echo off
cd /d "%~dp0"
python -m pip install -q -r requirements.txt
python -m pixelproof report --data data
start "" "data\report.html"
pause
