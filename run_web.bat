@echo off
chcp 65001 >nul
cd /d "%~dp0"
if exist ".venv\Scripts\activate.bat" call ".venv\Scripts\activate.bat"
where python >nul 2>nul
if errorlevel 1 (
  echo [오류] python 명령을 찾지 못했습니다.
  pause
  exit /b 1
)
python run_web.py
pause
