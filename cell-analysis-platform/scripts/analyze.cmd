@echo off
setlocal

set "SCRIPT_DIR=%~dp0"
set "CLIENT_PY=%SCRIPT_DIR%analyze_client.py"

where py >nul 2>nul
if %ERRORLEVEL% EQU 0 (
  py -3 "%CLIENT_PY%" %*
  exit /b %ERRORLEVEL%
)

where python >nul 2>nul
if %ERRORLEVEL% EQU 0 (
  python "%CLIENT_PY%" %*
  exit /b %ERRORLEVEL%
)

echo python/py is required to run "%CLIENT_PY%" 1>&2
exit /b 2
