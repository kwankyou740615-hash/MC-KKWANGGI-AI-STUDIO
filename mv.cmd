@echo off
setlocal
pushd "%~dp0" || exit /b 1
if not exist .venv\Scripts\python.exe (
  py -3 -m venv .venv || goto fail
)
if not exist .venv\mv-ready (
  .venv\Scripts\python.exe -m pip install -r requirements-mv.txt || goto fail
  echo ok>.venv\mv-ready
)
.venv\Scripts\python.exe -X utf8 mv_app.py && exit /b 0
:fail
pause
exit /b 1
