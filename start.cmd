@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
where py >nul 2>nul
if errorlevel 1 (
    python -X utf8 app.py
) else (
    py -3 -X utf8 app.py
)
if errorlevel 1 (
    echo.
    echo Python 3.10+ 와 Tk 설치 여부를 확인해 주세요. 자세한 내용은 README.md에 있습니다.
    pause
    popd
    exit /b 1
)
popd
