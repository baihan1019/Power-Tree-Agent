@echo off
cd /d "%~dp0"
echo Power Tree - offline fault rehearsal only
uv run --frozen python -m scripts.rehearse
if errorlevel 1 (
  pause
  exit /b 1
)
pause
