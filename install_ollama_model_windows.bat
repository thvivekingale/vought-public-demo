@echo off
setlocal
where ollama >nul 2>nul
if errorlevel 1 (
  echo Ollama is not installed. Install it from https://ollama.com/download
  pause
  exit /b 1
)
echo This downloads Qwen3 4B to your computer. It may use around 2.5 GB or more depending on the tag.
echo You only pay with disk space and local compute; no hosted AI API is used.
ollama pull qwen3:4b
echo.
echo Model ready. Open Vought and choose qwen3:4b in Settings.
pause
