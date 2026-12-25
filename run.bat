@echo off
rem WeChat Markdown Bubbles - silent launcher
rem Pick a Python whose key dependencies actually import (PATH pythonw may lack them).
setlocal
cd /d "%~dp0"

set "PYW="
call :pick "py.exe -3.11"
if not defined PYW call :pick "python.exe"
if not defined PYW (
  echo [ERROR] No Python found with required dependencies ^(playwright/pystray/uiautomation/markdown-it-py/Pillow^).
  echo         Install them for Python 3.11 first:
  echo           py -3.11 -m pip install -r requirements.txt
  pause
  exit /b 1
)

start "" "%PYW%" "%~dp0wechat_md.py"
endlocal
exit /b 0

:pick
rem Resolve pythonw.exe next to the candidate python.exe after probing imports.
set "PYW="
for /f "usebackq delims=" %%p in (`%~1 -c "import sys,os,playwright,pystray,uiautomation,markdown_it,PIL;p=os.path.join(os.path.dirname(sys.executable),'pythonw.exe');print(p if os.path.exists(p) else '')" 2^>nul`) do (
  if exist "%%p" set "PYW=%%p"
)
exit /b 0
