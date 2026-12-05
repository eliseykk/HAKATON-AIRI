@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || goto folder_failed

set "APP_PYTHON=.venv\Scripts\python.exe"
set "APP_STATE=.venv\fruit-detector-setup"
set "WEBVIEW_KEY=SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"

if not exist "desktop.py" goto files_missing
if not exist "requirements-desktop.txt" goto files_missing
if not exist "requirements.txt" goto files_missing

if not exist "%APP_PYTHON%" (
    echo Preparing the Python environment...
    call :create_venv
    if errorlevel 1 goto python_failed
)
"%APP_PYTHON%" -c "import sys; sys.exit(not ((3, 10) <= sys.version_info[:2] <= (3, 13)))" >nul 2>nul
if errorlevel 1 goto venv_failed

call :has_webview
if errorlevel 1 (
    echo Installing Microsoft Edge WebView2 Runtime...
    call :install_package Microsoft.EdgeWebView2Runtime
    call :has_webview
    if errorlevel 1 goto webview_failed
)

call :base_ready
if errorlevel 1 (
    echo Installing application dependencies. This may take a few minutes on first launch...
    "%APP_PYTHON%" -m pip --version >nul 2>nul
    if errorlevel 1 (
        "%APP_PYTHON%" -m ensurepip --upgrade
        if errorlevel 1 goto dependencies_failed
    )
    "%APP_PYTHON%" -m pip install -r requirements-desktop.txt
    if errorlevel 1 goto dependencies_failed
    if not exist "%APP_STATE%" mkdir "%APP_STATE%"
    if not exist "%APP_STATE%" goto dependencies_failed
    copy /y "requirements.txt" "%APP_STATE%\requirements.txt" >nul
    if errorlevel 1 goto dependencies_failed
    copy /y "requirements-desktop.txt" "%APP_STATE%\requirements-desktop.txt" >nul
    if errorlevel 1 goto dependencies_failed
)

if exist "requirements-model.txt" (
    fc /b "requirements-model.txt" "%APP_STATE%\requirements-model.txt" >nul 2>nul
    if errorlevel 1 (
        echo Installing model dependencies...
        "%APP_PYTHON%" -m pip install -r requirements-model.txt
        if errorlevel 1 goto dependencies_failed
        copy /y "requirements-model.txt" "%APP_STATE%\requirements-model.txt" >nul
        if errorlevel 1 goto dependencies_failed
    )
)

"%APP_PYTHON%" "desktop.py"
set "APP_EXIT=%ERRORLEVEL%"
popd
if not "%APP_EXIT%"=="0" pause
exit /b %APP_EXIT%

:create_venv
where py.exe >nul 2>nul
if not errorlevel 1 (
    for %%V in (3.12 3.13 3.11 3.10) do (
        py -%%V -c "import venv" >nul 2>nul
        if not errorlevel 1 (
            py -%%V -m venv ".venv"
            exit /b
        )
    )
)
for %%V in (312 313 311 310) do (
    if exist "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" (
        "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" -m venv ".venv"
        exit /b
    )
)
for /f "delims=" %%P in ('where python.exe 2^>nul') do (
    if /i not "%%~dpP"=="%LOCALAPPDATA%\Microsoft\WindowsApps\" (
        "%%P" -c "import sys, venv; sys.exit(not ((3, 10) <= sys.version_info[:2] <= (3, 13)))" >nul 2>nul
        if not errorlevel 1 (
            "%%P" -m venv ".venv"
            exit /b
        )
    )
)
echo Installing Python 3.12 for the current user...
call :install_package Python.Python.3.12
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" (
    "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" -m venv ".venv"
    exit /b
)
if exist "%LOCALAPPDATA%\Programs\Python\Launcher\py.exe" (
    "%LOCALAPPDATA%\Programs\Python\Launcher\py.exe" -3.12 -m venv ".venv"
    exit /b
)
exit /b 1

:install_package
where winget.exe >nul 2>nul
if errorlevel 1 (
    echo Windows Package Manager ^(WinGet^) is unavailable.
    exit /b 1
)
winget install --id "%~1" --exact --source winget --scope user --silent --accept-package-agreements --accept-source-agreements
exit /b

:has_webview
call :check_webview "HKLM\%WEBVIEW_KEY%" /reg:32
if not errorlevel 1 exit /b 0
call :check_webview "HKCU\%WEBVIEW_KEY%" /reg:32
if not errorlevel 1 exit /b 0
call :check_webview "HKCU\%WEBVIEW_KEY%" /reg:64
exit /b

:check_webview
for /f "tokens=3" %%V in ('reg query "%~1" /v pv %~2 2^>nul') do (
    if not "%%V"=="0.0.0.0" exit /b 0
)
exit /b 1

:base_ready
fc /b "requirements.txt" "%APP_STATE%\requirements.txt" >nul 2>nul
if errorlevel 1 exit /b 1
fc /b "requirements-desktop.txt" "%APP_STATE%\requirements-desktop.txt" >nul 2>nul
if errorlevel 1 exit /b 1
"%APP_PYTHON%" -c "from importlib.util import find_spec; import sys; sys.exit(not all(find_spec(name) for name in ('gradio', 'PIL', 'webview')))" >nul 2>nul
exit /b

:files_missing
echo Extract the complete ZIP first. Run start.cmd from the folder containing desktop.py.
goto failed

:python_failed
echo Could not prepare Python. Check the message above or install Python 3.12 from python.org, then retry.
goto failed

:venv_failed
echo Could not use the existing .venv environment. See the startup section in README.md.
goto failed

:webview_failed
echo WebView2 Runtime is missing. See the startup section in README.md.
goto failed

:dependencies_failed
echo Dependency setup failed. Check the message above and run start.cmd again.
goto failed

:failed
popd

:folder_failed
pause
exit /b 1
