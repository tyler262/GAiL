@echo off
REM Build GAiL-Scout.exe (the tribe member collector). Run from the repo root:
REM   scripts\build_scout_exe.bat
REM Output: dist\GAiL-Scout.exe  — send this single file to your members.

python -m pip install --upgrade pip
python -m pip install pyinstaller

python -m PyInstaller --onefile --noconsole --name GAiL-Scout --clean scout_app.py

echo.
echo Done. Send dist\GAiL-Scout.exe to your tribe members along with
echo the webhook URL (docs\MEMBER_GUIDE.md explains their 60-second flow).
pause
