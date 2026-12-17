@echo off
setlocal
pushd "%~dp0"
set "PYTHONUTF8=1"
if /i "%~1"=="--smoke" goto smoke
python -u jianyun_server-master\verification\preview.py --open
set "rc=%errorlevel%"
if errorlevel 1 pause
goto done
:smoke
python -u jianyun_server-master\verification\preview.py --smoke
set "rc=%errorlevel%"
:done
popd
endlocal & exit /b %rc%
