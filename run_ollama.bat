@echo off
cd /d "%~dp0"
echo Installing Python packages (only the first time)...
python -m pip install -q -r requirements.txt
echo.
echo Make sure Ollama is running (open the Ollama app first).
echo Model 1 of 2: qwen2.5vl:3b
ollama pull qwen2.5vl:3b
python -m pixelproof eval --data data --model ollama:qwen2.5vl:3b
echo.
echo Model 2 of 2: gemma3:4b
ollama pull gemma3:4b
python -m pixelproof eval --data data --model ollama:gemma3:4b
echo.
echo Done. Opening the report...
start "" "data\report.html"
pause
