@echo off
chcp 65001 >nul
title FBT Relay bridge
cd /d "%~dp0"
set "VRCAL_AUTO_CONFIRM=1"
set "VRCAL_TPOSE_MODE=canonical"
set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
"%PY%" -u -m fbt_relay bridge --source openvr --sink driver --listen-port 9100
echo.
echo Bridge stopped.
pause
