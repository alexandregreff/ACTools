@echo off
rem Gera o programa e o instalador na pasta dist (precisa do Inno Setup 6)
cd /d "%~dp0"
.venv\Scripts\python -m pip install -q -r requirements.txt pyinstaller || exit /b 1
.venv\Scripts\python -m PyInstaller ACTools.spec --noconfirm || exit /b 1
set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
"%ISCC%" /Qp instalador.iss
