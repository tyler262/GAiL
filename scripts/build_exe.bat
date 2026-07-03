@echo off
REM Build GAiL.exe (Windows). Run from the repo root:  scripts\build_exe.bat
REM Requires Python 3.10+ installed. Output: dist\GAiL.exe

python -m pip install --upgrade pip
python -m pip install -r requirements.txt pyinstaller

python -m PyInstaller --onefile --name GAiL --clean gail_app.py

echo.
echo Done. Your exe is at dist\GAiL.exe
echo Double-click it - gail.json and gail_data\ are created next to the exe.
pause
