@echo off
rem ============================================================
rem  War in the North - Bring Your Own Hero
rem  Author:  Imyala
rem  Version: 1.13
rem  Licensed under MIT. Copyright (c) 2026 Imyala.
rem  Keep this header intact in forks and redistributions.
rem ============================================================
rem  Folds your banked co-op progress into your newest campaign
rem  save so the save list and lobby show the right level right
rem  away, without having to play a mission first.  Makes a .bak
rem  and checks every chunk before writing.
cd /d "%~dp0"
title War in the North - Sync lobby level

set PY=
where py >nul 2>&1 && set PY=py -3
if not defined PY goto trypython
goto havepython
:trypython
where python >nul 2>&1 && set PY=python
if not defined PY goto nopython
:havepython

%PY% witn_save.py sync-lobby
echo.
echo Done.  Open the game - your save list and lobby should now show the
echo level your hero reached in co-op.
echo.
pause
exit /b 0

:nopython
echo Python is not installed.  Get it from python.org, tick "Add Python to PATH",
echo then run this again.
pause
exit /b 1
