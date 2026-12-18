@echo off
chcp 65001 >nul
title AI Consumer Panel - DEMO
cd /d "%~dp0"
set PY=python
where python >nul 2>nul || set PY=py -3
%PY% -P -X utf8 tools\demo_local.py %*
pause
