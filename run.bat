@echo off
rem WeChat Markdown Bubbles - silent launcher
setlocal
cd /d "%~dp0"
where pythonw.exe >nul 2>nul
if errorlevel 1 (
  echo [ERROR] pythonw.exe not found. Install Python 3.11 and add it to PATH,
  echo         then run: python -m pip install -r requirements.txt
  pause
  exit /b 1
)
start "" pythonw.exe "%~dp0wechat_md.py"
endlocal
