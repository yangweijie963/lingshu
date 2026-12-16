@echo off
REM Debug launcher (may flash a console). Prefer the .vbs for daily use.
REM ASCII-only: cmd.exe on Chinese Windows may misparse UTF-8 comments.
cd /d "%~dp0"

if not exist "%~dp0.venv\Scripts\pythonw.exe" (
  echo Missing .venv\Scripts\pythonw.exe
  echo See docs\windows-desktop.md
  pause
  exit /b 1
)

start "" /wait "%~dp0.venv\Scripts\pythonw.exe" -m lingshu desktop -w "%~dp0."
exit /b %ERRORLEVEL%
