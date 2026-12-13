@echo off
setlocal
title LumiMotion Atelier
pushd "%~dp0" || exit /b 1
if not exist "runtime\.complete" (
    echo Preparing the verified Windows runtime. First launch may take a few minutes.
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\bootstrap.ps1"
    if errorlevel 1 goto :failure
)
if not exist "runtime\python.exe" goto :failure
echo LumiMotion Atelier is starting. Keep this window open while working.
"%~dp0runtime\python.exe" -B -X utf8 "%~dp0studio.py" serve
if errorlevel 1 goto :failure
popd
exit /b 0
:failure
echo Startup failed. Check the message above and the README.
pause
popd
exit /b 1
