@echo off
cd /d "%~dp0"
echo Installing Python packages (only the first time)...
python -m pip install -q -r requirements.txt
echo.
if "%GEMINI_API_KEY%"=="" set /p GEMINI_API_KEY=Paste your Gemini API key and press Enter: 
if "%GEMINI_MODEL%"=="" set GEMINI_MODEL=gemini-3.5-flash-lite
echo Running %GEMINI_MODEL%. The free tier allows about 9 requests a minute, so the full set takes about an hour.
echo If it stops because of the daily quota, run this file again later and it carries on.
python -m pixelproof eval --data data --model gemini:%GEMINI_MODEL%
echo.
echo Done. Opening the report...
start "" "data\report.html"
pause
