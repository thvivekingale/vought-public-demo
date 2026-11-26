@echo off
setlocal
cd /d "%~dp0"
echo.
echo  VOUGHT - LOCAL OPEN SOURCE EDITION
echo  ----------------------------------
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 server.py
) else (
  python server.py
)
if errorlevel 1 (
  echo.
  echo Vought could not start. Check the error above.
  pause
)
