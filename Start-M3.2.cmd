@echo off
cd /d "%~dp0"
echo Power Tree M3.2 - http://127.0.0.1:8765
uv run --frozen python -m scripts.start
if errorlevel 1 pause
