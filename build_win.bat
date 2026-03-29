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

echo [Step 4] Packaging into a single clean EXE...
pyinstaller --noconfirm --noconsole --onefile --clean --name "Autosorter" --icon "%~dp0app.ico" --add-data "%~dp0app.ico;." main.py

echo [Step 5] Moving EXE to project root...
if exist "dist\Autosorter.exe" (
    move /y "dist\Autosorter.exe" ".\Autosorter.exe"
    echo.
    echo ===================================================
    echo  Build DONE! Autosorter.exe is ready in root dir.
    echo  Users can now directly double-click it to launch.
    echo ===================================================
) else (
    echo ERROR: Build failed. Check output above.
)

pause
