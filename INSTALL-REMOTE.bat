@echo off
rem Paths here can contain '!' (for example a folder named !Games). With delayed
rem expansion on - a registry default or cmd /v:on - cmd would eat that character.
setlocal DisableDelayedExpansion
set "PSModulePath="
title Ultimate AI Starter Bundle - Remote Installer
echo.
echo  Ultimate AI Starter Bundle Remote Installer
echo  ============================================
echo  This downloads the latest release from GitHub and
echo  runs the full installer (skills, tools, MCP, gates,
echo  SOUL + AIO preamble for every agent).
echo.
echo  Press Ctrl+C to cancel.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://raw.githubusercontent.com/SenjuWoo/Ultimate-AI-Starter-Bundle/main/INSTALL-REMOTE.ps1 | iex"
set "EXITCODE=%ERRORLEVEL%"
echo.
echo Exit code: %EXITCODE%
if /I not "%UABS_NO_PAUSE%"=="1" pause
exit /b %EXITCODE%
