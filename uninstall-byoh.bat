@echo off
rem ============================================================
rem  War in the North - Bring Your Own Hero
rem  Author:  Imyala
rem  Version: 1.13
rem  Licensed under MIT. Copyright (c) 2026 Imyala.
rem  Keep this header intact in forks and redistributions.
rem ============================================================
cd /d "%~dp0"
title War in the North - Bring Your Own Hero (uninstall)

if not exist witn.exe goto nogame

set PY=
where py >nul 2>&1 && set PY=py -3
if not defined PY goto trypython
goto havepython
:trypython
where python >nul 2>&1 && set PY=python
if not defined PY goto nopython
:havepython

%PY% witn_byoh.py --revert
echo.
pause
exit /b 0

:nopython
echo Python is not installed - get it from python.org.
pause
exit /b 1

:nogame
echo Put this file in your War in the North folder - the one with witn.exe.
pause
exit /b 1
