@echo off
setlocal
cd /d "%~dp0\.."

echo === Dragonborn Control Center Windows Build ===
if exist ".venv\Scripts\python.exe" (
    set "PY=.venv\Scripts\python.exe"
) else (
    set "PY=python"
)

echo [1/3] Generating icon and version info...
"%PY%" scripts\generate_assets.py
if errorlevel 1 exit /b 1

echo [2/3] Running automated test suite...
"%PY%" -m pytest -q
if errorlevel 1 exit /b 1

echo [3/3] Packaging standalone EXE with PyInstaller...
"%PY%" -m PyInstaller --clean --noconfirm DragonbornControlCenter.spec
if errorlevel 1 exit /b 1

echo Build succeeded: dist\DragonbornControlCenter.exe
endlocal
