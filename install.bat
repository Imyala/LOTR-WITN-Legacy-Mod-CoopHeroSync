@echo off
cd /d "%~dp0"
title War in the North - Co-op Hero Sync

if not exist witn.exe goto nogame

set PY=
where py >nul 2>&1 && set PY=py -3
if not defined PY goto trypython
goto havepython
:trypython
where python >nul 2>&1 && set PY=python
if not defined PY goto nopython
:havepython

echo.
echo   Add the F5 quicksave key to witn.exe?
echo   Answer n if you already installed the Ultrawide package - it has it.
set /p Q=  [Y/n]: 
if /i "%Q%"=="n" goto skippatch
%PY% witn_patch.py --no-res --no-gui
if errorlevel 1 goto failed
:skippatch

echo.
echo   Your three heroes, from your newest save:
echo.
%PY% witn_save.py latest
if errorlevel 1 goto nosaves

echo.
set /p SLOT=  Which hero slot is yours (0, 1 or 2)? 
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
echo   Check the hero marked "yours" above is the one you actually play.
echo   If it is not, run install.bat again and pick a different slot.
echo.
echo   Before you play, in this folder, run:   witn_coop.py watch
echo   Leave it running.  Your friend does the same with a DIFFERENT slot.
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
