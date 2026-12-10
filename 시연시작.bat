@echo off
chcp 65001 >nul
title AI Consumer Panel - DEMO
cd /d "%~dp0"
python -P -X utf8 tools\demo_local.py %*
pause
