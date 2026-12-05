@echo off
setlocal
pushd "%~dp0"
if errorlevel 1 (
    echo Could not open the application folder.
    pause
    exit /b 1
)

set "PYTHON=.venv\Scripts\python.exe"
if not exist "%PYTHON%" (
    echo Python environment is missing. Follow the setup steps in README.md.
    popd
    pause
    exit /b 1
)

"%PYTHON%" "desktop.py"
set "APP_EXIT=%ERRORLEVEL%"
popd
if not "%APP_EXIT%"=="0" pause
exit /b %APP_EXIT%
