@echo off
rem Read-only diagnostic: print detected bubbles and Markdown info; no overlay is created.
chcp 65001 >nul
cd /d "%~dp0"
python "%~dp0wechat_md.py" --diagnose
echo.
pause
