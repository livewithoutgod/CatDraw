@echo off
cd /d "%~dp0"
echo ============================================
echo   CatDraw V2.0 - Build (onefile exe)
echo ============================================
echo.

pyinstaller --clean --noconfirm --onefile --windowed --icon="catdraw.ico" --name="CatDraw2.0" --hidden-import=edge_tts --collect-submodules edge_tts --hidden-import=aiohttp --hidden-import=aiosignal --hidden-import=multidict --hidden-import=yarl --hidden-import=frozenlist --hidden-import=attrs --hidden-import=certifi --collect-data certifi --hidden-import=pygame --hidden-import=pyttsx3.drivers --hidden-import=pyttsx3.drivers.sapi5 --hidden-import=pythoncom CatDraw.py

echo.
if exist "dist\CatDraw2.0.exe" (
  echo [OK] Build success: dist\CatDraw2.0.exe
) else (
  echo [FAIL] Build failed. See the log above.
)
echo.
pause
