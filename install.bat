@echo off
rem ============================================================
rem  War in the North - Co-op Hero Sync
rem  Author:  Imyala
rem  Version: 1.5.1
rem  Licensed under MIT. Copyright (c) 2026 Imyala.
rem  Keep this header intact in forks and redistributions.
rem ============================================================
cd /d "%~dp0"
title War in the North - Co-op Hero Sync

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

echo.
echo   Adding the F5 / F6 save keys to witn.exe ...
echo   If you already installed the Ultrawide package this is skipped - that
echo   package already has them.
echo.
%PY% witn_patch.py --save-only
if errorlevel 1 echo   ^(skipped - see the message above; carrying on^)

echo.
echo   Your three heroes, from your newest save:
echo.
%PY% witn_save.py latest
if errorlevel 1 goto nosaves

echo.
echo   Which hero do you actually play?  Answer with the name - dwarf, elf or
echo   human (or farin / andriel / eradan).  It is the one you will pick on
echo   the Fellowship Lobby screen every time you join.  A bare 0, 1 or 2
echo   also works if you would rather use the slot number above.
set /p SLOT=  Your hero:
set /p NAME=  A short name for yourself:
echo.
echo   The shared folder both machines can see - Dropbox, OneDrive,
echo   Google Drive, Syncthing, a network share.
set /p SHARE=  Shared folder: 

%PY% witn_coop.py init --share "%SHARE%" --name "%NAME%" --slot %SLOT%
if errorlevel 1 goto failed

echo.
%PY% witn_coop.py status
echo.
echo   Check the hero marked "yours" above is the one you actually play, and
echo   remember the name - that is the one to pick in the lobby every time.
echo   If it is wrong, run install.bat again and name a different hero.
echo.
echo   Before you play, in this folder, run:   witn_coop.py watch
echo   Leave it running.  Your friend does the same with a DIFFERENT hero.
echo.
pause
exit /b 0

:nosaves
echo.
echo   No saves found yet.  Play to the first checkpoint (or press F5 in
echo   game once the patch is in), then run install.bat again.
echo.
pause
exit /b 1

:nogame
echo.
echo   witn.exe is not in this folder.
echo   Copy every file from this package into your game folder, the one
echo   that contains witn.exe, then run install.bat from there:
echo       ...\steamapps\common\LORWIN
echo.
pause
exit /b 1

:nopython
echo.
echo   Python 3 was not found.
echo   Install it from https://www.python.org/downloads/ and tick
echo   "Add python.exe to PATH" on the first page of the installer,
echo   then run this again.
echo.
pause
exit /b 1

:failed
echo.
echo   Something went wrong - the message above says what.  Nothing was left
echo   half-applied.
echo.
pause
exit /b 1
