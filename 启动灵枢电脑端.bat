@echo off
REM 推荐：双击同目录的「启动灵枢电脑端.vbs」，不会出现控制台黑窗。
REM 本 bat 仅作调试入口（会显示控制台）；正式使用请用 .vbs。
cd /d "%~dp0"

if not exist "%~dp0.venv\Scripts\pythonw.exe" (
  echo 未找到 .venv\Scripts\pythonw.exe
  echo 请先按 docs\windows-desktop.md 完成安装。
  pause
  exit /b 1
)

REM 用 pythonw 启动，避免把控制台当成主界面；若仍闪一下黑窗，请改双击 .vbs
start "" /wait "%~dp0.venv\Scripts\pythonw.exe" -m lingshu desktop -w "%~dp0."
exit /b %ERRORLEVEL%
