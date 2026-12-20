@echo off
rem Builds dist\MusicRPC.exe (Windows 10/11, Python 3.10+)
cd /d "%~dp0"
python -m venv .venv || goto :fail
call .venv\Scripts\activate.bat
python -m pip install -q --upgrade pip
pip install -q -r requirements-dev.txt || goto :fail
python tools\make_icon.py || goto :fail
pyinstaller --noconfirm MusicRPC.spec || goto :fail
echo.
echo Done: dist\MusicRPC.exe
exit /b 0
:fail
echo Build failed.
exit /b 1
