@echo off
echo ===================================================
echo  Autosorter - One-Click Build Tool
echo ===================================================

cd /d "%~dp0"

echo [Step 1] Installing / verifying dependencies...
python -m pip install pyinstaller PyQt6 watchdog send2trash --quiet

echo [Step 2] Cleaning up old build files...
if exist "dist" rmdir /s /q "dist"
if exist "build" rmdir /s /q "build"
if exist "Autosorter.spec" del /q "Autosorter.spec"

echo [Step 3] Verifying root app.ico...
python icon_gen.py
if errorlevel 1 (
    echo ERROR: app.ico is missing or invalid. Build aborted.
    exit /b 1
)

echo [Step 4] Packaging into single EXE mode...
pyinstaller --noconfirm --noconsole --onefile --clean --name "Autosorter" --icon "%~dp0app.ico" --add-data "%~dp0app.ico;." main.py

echo [Step 5] Copying runtime config...
if exist "config.json" (
    copy /y "config.json" "dist\config.json" >nul
    echo [OK] dist\config.json updated.
) else (
    echo WARNING: config.json not found. Update source may be unavailable.
)

echo [Step 6] Verifying dist output...
if exist "dist\Autosorter.exe" (
    echo.
    echo ===================================================
    echo  Build DONE! dist\Autosorter.exe is ready.
    echo  First launch will show onboarding and install path selection.
    echo ===================================================
) else (
    echo ERROR: Build failed or output EXE missing. Check output above.
)

pause
