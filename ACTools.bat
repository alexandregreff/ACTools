@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo Preparando o ACTools pela primeira vez, aguarde...
  python -m venv .venv
  .venv\Scripts\python -m pip install -q -r requirements.txt
)
if not exist ".venv\Lib\site-packages\openpyxl" (
  echo Atualizando o ACTools, aguarde...
  .venv\Scripts\python -m pip install -q -r requirements.txt
)
start "" ".venv\Scripts\pythonw.exe" main.py
