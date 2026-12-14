@echo off
cd /d "%~dp0"
if exist "dist\Sayfa.exe" (
  start "" "dist\Sayfa.exe"
) else (
  ".venv\Scripts\pythonw.exe" main.py
)
