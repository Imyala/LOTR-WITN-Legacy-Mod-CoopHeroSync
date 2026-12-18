@echo off
rem ============================================================
rem  War in the North - Bring Your Own Hero
rem  Author:  Imyala
rem  Version: 1.12.3
rem  Licensed under MIT. Copyright (c) 2026 Imyala.
rem  Keep this header intact in forks and redistributions.
rem ============================================================
cd /d "%~dp0"
title War in the North - Bring Your Own Hero (uninstall)

if not exist witn.exe goto nogame

rem --- find a Python 3 that actually runs.  "where python" is not enough: on
rem     a fresh Windows it finds the Microsoft Store placeholder, which is not
rem     Python at all.  Each candidate is asked to start and say it is 3.x.
set PY=
py -3 -c "import sys; sys.exit(0 if sys.version_info[0] == 3 else 1)" >nul 2>&1
if not errorlevel 1 set PY=py -3
if defined PY goto havepython
python -c "import sys; sys.exit(0 if sys.version_info[0] == 3 else 1)" >nul 2>&1
if not errorlevel 1 set PY=python
if defined PY goto havepython
python3 -c "import sys; sys.exit(0 if sys.version_info[0] == 3 else 1)" >nul 2>&1
if not errorlevel 1 set PY=python3
if defined PY goto havepython
goto nopython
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
