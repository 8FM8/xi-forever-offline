@echo off
setlocal
cd /d "%~dp0"
echo Stringcutter and Carbuncle's Crescent - standalone items for Forever Offline
echo Close the FFXI client and stop the game server processes first. Keep MariaDB running.
echo If you enabled the earlier Stringcutter_and_Crescent DAT overlay, disable it.
echo.
python client_items.py check
if errorlevel 1 goto failed
python server_items.py check
if errorlevel 1 goto failed
python client_items.py install
if errorlevel 1 goto failed
python server_items.py install
if errorlevel 1 goto failed
echo.
echo Start your game server and client. GM commands:
echo     !additem 23030
echo     !additem 23031
pause
exit /b 0
:failed
echo.
echo Setup did not finish. Read the message above and START_HERE.md, then rerun.
pause
exit /b 1
