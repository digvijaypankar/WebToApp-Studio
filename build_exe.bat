@echo off
setlocal enabledelayedexpansion

echo ===================================================
echo   WebToApp Studio - PyInstaller Build Script
echo ===================================================
echo.

:: Ensure Python is available
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Python is not installed or not in PATH!
    pause
    exit /b 1
)

:: Install dependencies
echo [1/3] Checking and installing Python dependencies...
pip install -r requirements.txt
if %errorlevel% neq 0 (
    echo [ERROR] Failed to install required dependencies.
    pause
    exit /b 1
)

:: Clean previous build artifacts
echo.
echo [2/3] Cleaning previous build folders...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if exist WebToAppBuilder.spec del /q WebToAppBuilder.spec

:: Compile into single standalone executable
echo.
echo [3/3] Compiling standalone Windows executable (WebToAppBuilder.exe)...
pyinstaller --noconfirm --clean --onefile --windowed ^
    --name "WebToAppBuilder" ^
    --collect-all PIL ^
    --hidden-import "PIL._tkinter_finder" ^
    --hidden-import "queue" ^
    --hidden-import "urllib.request" ^
    --hidden-import "plistlib" ^
    main.py

if %errorlevel% neq 0 (
    echo.
    echo [ERROR] PyInstaller compilation failed! Check output above.
    pause
    exit /b 1
)

echo.
echo ===================================================
echo   BUILD SUCCESSFUL!
echo   Executable location: dist\WebToAppBuilder.exe
echo ===================================================
echo.
pause
