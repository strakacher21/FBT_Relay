@echo off
chcp 65001 >nul
title FBT Relay
cd /d "%~dp0"
set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
"%PY%" -u -m fbt_relay gui
