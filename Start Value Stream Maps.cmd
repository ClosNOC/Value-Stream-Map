@echo off
setlocal
rem Never run a program that merely lies beside this file.
set "NoDefaultCurrentDirectoryInExePath=1"
title Value stream maps
cd /d "%~dp0"

where $PATH:uv >nul 2>nul
if %errorlevel%==0 goto ready
if exist "%USERPROFILE%\.local\bin\uv.exe" set "PATH=%USERPROFILE%\.local\bin;%PATH%" & goto ready
if exist "%LOCALAPPDATA%\Microsoft\WinGet\Links\uv.exe" set "PATH=%LOCALAPPDATA%\Microsoft\WinGet\Links;%PATH%" & goto ready

echo.
echo   One small helper program is missing: uv, made by Astral.
echo   It fetches the parts this program needs. It does not need administrator rights.
echo.
where $PATH:winget >nul 2>nul
if errorlevel 1 goto manual
choice /c YN /m "  Install uv now, from the Windows package catalogue"
if errorlevel 2 goto manual
winget install --id astral-sh.uv --exact --source winget --scope user
if exist "%LOCALAPPDATA%\Microsoft\WinGet\Links\uv.exe" set "PATH=%LOCALAPPDATA%\Microsoft\WinGet\Links;%PATH%"
where $PATH:uv >nul 2>nul
if %errorlevel%==0 goto ready
echo.
echo   Close this window and double-click the start file once more.
pause
exit /b 1

:manual
echo.
echo   Install uv from https://docs.astral.sh/uv/ and double-click this file again.
pause
exit /b 1

:ready
if exist "frontend\dist\index.html" goto run
where $PATH:npm >nul 2>nul
if errorlevel 1 goto nopages
echo   Building the pages. This happens once.
pushd frontend
call npm ci --ignore-scripts --no-audit --no-fund && call npm run build
popd
if exist "frontend\dist\index.html" goto run

:nopages
echo.
echo   This copy holds the source code only. Download the ready-made zip file from the
echo   Releases page of the project, or install Node.js 24 and start this file again.
pause
exit /b 1

:run
echo   Starting. The first time takes a few minutes, because the parts are fetched.
pushd backend
uv sync --frozen --no-dev --extra mcp --no-install-project --quiet
if errorlevel 1 (popd & pause & exit /b 1)
popd
set "PYTHONPATH=%~dp0backend\src"
"%~dp0backend\.venv\Scripts\python.exe" -m vsm.launch %*
if errorlevel 1 pause
