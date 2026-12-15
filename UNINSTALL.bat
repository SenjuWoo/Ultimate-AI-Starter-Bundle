@echo off
rem Paths here can contain '!' (for example a folder named !Games). With delayed
rem expansion on - a registry default or cmd /v:on - cmd would eat that character.
setlocal DisableDelayedExpansion
set "PSModulePath="
set "PYTHONPATH="
set "PYTHONHOME="
title Ultimate AI Starter Bundle - uninstall
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0UNINSTALL.ps1" %*
set "EXITCODE=%ERRORLEVEL%"
echo.
if "%~1"=="" echo Nothing was changed. Run "UNINSTALL.bat -Apply" to remove what is listed above.
if /I not "%UABS_NO_PAUSE%"=="1" pause
exit /b %EXITCODE%
