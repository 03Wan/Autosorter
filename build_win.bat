@echo off
setlocal
cd /d "%~dp0"

echo ===================================================
echo  Autosorter - Windows Build Tool
echo ===================================================
echo This wrapper uses build.py as the single build source.

python build.py
if errorlevel 1 (
    echo Build failed. Review the error above.
    exit /b 1
)

echo Build completed: dist\Autosorter.exe
endlocal
