@echo off
setlocal
set "PYTHONUTF8=1"
cd /d "%~dp0" || exit /b 1
if exist dist (echo Please use a fresh workspace without dist. & exit /b 1)
if exist build (echo Please use a fresh workspace without build. & exit /b 1)
echo [1/2] Preparing Windows resources
python prepare_win.py
if errorlevel 1 exit /b %errorlevel%
echo [2/2] Building the Windows application
python -m PyInstaller --noconfirm --clean DingZhen.spec
if errorlevel 1 exit /b %errorlevel%
echo [OK] Windows build ready in dist
exit /b 0
